# Human-in-the-Loop (HITL) AI Voice Agent

**Submission for the Frontdesk Engineering Test**

---

## 1. Executive Summary

This document outlines the architecture of a **Human-in-the-Loop (HITL)** AI voice agent, built to fulfill the Frontdesk Engineering Test.

The goal was to build an AI agent that can _escalate intelligently, learn, and get smarter over time._  
The system achieves this through a **two-service, decoupled architecture** that implements both:

- **Phase 1:** Asynchronous, text-based support
- **Phase 2:** Synchronous, real-time call transfers

### Components

- **AI Voice Agent (`/voice-ai-agent`)**  
  A "smart" agent (using `livekit-agents v1.2`) that acts as the _ears and mouth_.  
  It connects to **LiveKit**, handles the **STT/LLM/TTS** pipeline, and has admin-level tools to perform SIP transfers.

- **Backend API (`/voice-ai-backend`)**  
  A stateless **FastAPI** backend that acts as the _brain_.  
  It handles business logic — RAG search (via **QDrant**), database state (**DynamoDB**), and supervisor availability.

- **Supervisor UI (`/supervisor-ui`)**  
  A placeholder frontend dashboard demonstrating supervisor login, presence, and ticket management.

### Self-Improving System

When a supervisor resolves a ticket (from a live call or pending request), the new Q&A pair is automatically embedded and added to **QDrant**, making the AI smarter for future calls.

---

## 2. Tech Stack

### AI Agent (Service 1)

- **Runtime:** Python 3.12
- **Framework:** `livekit-agents v1.2` (real-time audio pipeline)
- **AI Plugins:** `openai` (STT, LLM, TTS), `silero` (VAD)
- **Comms:** `httpx` (to call Backend API)

### Backend API (Service 2)

- **Runtime:** Python 3.12
- **Framework:** FastAPI
- **Database (NoSQL):** AWS DynamoDB (state)
- **Database (Vector):** QDrant Cloud (for RAG)
- **Database (ODM):** PynamoDB (Mongoose-like ORM for DynamoDB)
- **Services:** Twilio SDK (for SMS)

### Frontend (Service 3)

- **Framework:** React
- **Data Fetching:** React Query (polling & mutations)
- **Real-time:** WebSocket (for presence)

### Deployment Targets

- **Production:** AWS SAM (Serverless Application Model)
  - Lambda (compute), API Gateway (endpoint), Docker (build)
- **Demo:**
  - Backend → Render (Web Service)
  - Agent → Localhost (hybrid setup)

---

## 3. High-Level Architecture

The system is a **decoupled, two-service architecture** — the agent handles the call; the backend handles the data.

### AI Voice Agent (`/voice-ai-agent`)

- Runs as a persistent worker (locally or on Render Background Worker).
- Connects to **LiveKit Cloud**, idles waiting for a job.
- Handles full STT → LLM → TTS loop.
- Uses `ctx.api` to perform SIP transfers.

### Backend API (`/voice-ai-backend`)

- Stateless FastAPI server (deployed on Render).
- No LiveKit logic — acts as the "phonebook" and "ticket-taker" for the agent.

---

## 4. Core Logic: The "Pessimistic" Escalation Flow

The system’s intelligence is built around a **fail-safe, event-driven workflow** designed for reliability and minimal latency.

![Flowchart](Screenshot%202025-11-10%20at%2020.50.25.png)

This flow ensures user queries are **always resolved or escalated** safely.

### 1. User Interaction

User connects to the Agent and asks a question.

### 2. Knowledge Retrieval (RAG Search)

- Backend performs a RAG search across the knowledge base.
- If relevant docs found → Agent replies with context and waits.
- If none found → Proceed to ticket creation.

### 3. Pessimistic Ticket Creation

Backend immediately creates a **Request Ticket** in DynamoDB and searches for a Supervisor who:

- Is **ONLINE**
- Has the **oldest `last_call_handled_at`** within the past 30 minutes

### 4. Supervisor Availability Check

- If supervisor available → Ticket → `pending_summary`, Agent notified.
- If none available → Ticket → `pending_resolution`, user informed ticket created.

### 5. User Decision (The Fork)

- If **user accepts**, Agent triggers `transfer_to_supervisor_phone` — sends context via SMS and connects through SIP.
- If **user declines**, Agent triggers `decline_transfer`, deleting transfer entry and reverting ticket to `pending_resolution`.

### 6. Resolution & Knowledge Sync

When a supervisor resolves a ticket:

- `pending_resolution` → sends SMS with summary.
- `pending_summary` → no SMS sent.  
  In both cases, **QDrant Knowledge Base is updated** with the new answer.

---

## 5. Key Design Decisions

### 5a. Database: To SQL or NoSQL?

**Why DynamoDB (NoSQL)?**

- **Truly Serverless:** Scales from 0 to millions with no config.
- **No VPC = No Cold Starts:** Avoids Lambda → VPC latency.
- **Global Secondary Indexes (GSIs):** Enable instant query filtering for routing and dashboards.

**3-Table Schema (Managed by PynamoDB):**

1. **Supervisors Table** – Manages auth/presence.
   - GSI: `AvailabilityIndex` → “Longest Idle” routing engine.
2. **Requests Table** – Master log of all escalated queries.
   - GSI: `StatusAndDateIndex` → Supervisor’s “Pending Tickets.”
3. **Transfers Table** – Logs every live transfer attempt.
   - TTL: Auto-deletes after 24 hours (keeps DB clean).

---

### 5b. Deployment: Structure vs. Speed

#### The Ideal Architecture (Structure)

- **Location:** `/voice-ai-backend`
- **What:** `template.yaml` + multi-stage Dockerfile for SAM/Lambda deployment
- **Why:** Scalable, reproducible, cost-effective, fully serverless

#### The Roadblock (“Hell”)

- Complex build issues: `gcc` versions, `numpy` C-extensions, `arm64 vs. x86` images, etc.
- AWS Lambda build layer limitations for ML-heavy packages.

#### The Pivot (Speed)

- **Location:** Render (Web Service)
- **Why:**
  - Handles `torch/sentence-transformers` builds natively
  - Provides persistent disk (`/var/data`)
  - Simple FastAPI support

✅ **Conclusion:** Pivoting from AWS build hell to Render to meet demo goals is an _engineering judgment call_ — prioritizing working deliverables over non-core infra debugging.

---

## 6. How to Run This Demo (Hybrid Setup)

This demo proves the **decoupled architecture** works seamlessly — at $0 cost.

### Backend (`/voice-ai-backend`)

- Deployed on **Render** (Web Service tier).

### Agent (`/voice-ai-agent`)

Run locally to connect with live backend.

```bash
cd voice-ai-agent
# Follow setup in voice-ai-agent/README.md
# Fill out .env.local with Render backend URL
python src/agent.py
```
