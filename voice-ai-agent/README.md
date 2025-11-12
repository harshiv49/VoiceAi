# Service 2: The AI Voice Agent ("The Ears & Mouth")

This is a "smart" AI agent built on the **`livekit-agents` v1.2** framework. Its only job is to handle the real-time call, transcribe, and use an LLM to route tasks to our backend API.

**Services:**

- `livekit-agents` (for the core STT/LLM/TTS pipeline)
- `openai` (as the plugin for STT, LLM, and TTS)
- `httpx` (to make API calls to our backend)
- `livekit.protocol` (to make the "cold transfer" SIP call)

---

## 1. Local Setup & Running (This is the Demo)

This agent is designed to run locally for the demo, connecting to the _deployed_ backend on Render.

1.  **Create a Virtual Environment:**

    ```bash
    uv venv
    source .venv/bin/activate
    ```

2.  **Install Dependencies:**
    (This project uses a `pyproject.toml` file.)

    ```bash
    uv pip install -e .
    ```

3.  **Set Up `.env.local` File:**
    Create a file named `.env.local` in this folder. Use `.env.local.example` as a template. You must fill in:

    - `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`
    - `LIVEKIT_SIP_TRUNK_ID` (From your LiveKit project, for the phone transfer)
    - `OPENAI_API_KEY`
    - `API_BACKEND_URL` (Set to: `https://voiceaibackend.onrender.com`)
    - `MY_BACKEND_SECRET_KEY` (The secret key that matches the backend)

4.  **Run the Agent:**
    ```bash
    python src/agent.py
    ```
    The agent will start and log: `INFO livekit.agents - Starting LiveKit Voice Agent Worker...`
    It is now "idle" and waiting for a call.

---

## 2. Deployment (Render)

For a production setup, this agent would be deployed as a **"Background Worker"** on Render.

- **Build Command:** `uv pip install -e .`
- **Start Command:** `python src/agent.py`
- **Plan:** "Starter" ($7/mo) or "Standard" ($15/mo), as this is a CPU-intensive, 24/7 process.
- **Environment Variables:** All variables from the `.env.local` file must be added to the Render environment.
