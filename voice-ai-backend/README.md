# Service 1: The Backend API ("The Brain")

This is a FastAPI application that serves as the "brain" for the AI Voice Agent. It is 100% stateless and designed to be deployed as a standard web server (on Render) or as a serverless function (via the included `template.yaml`).

**Services:**

- **FastAPI:** For the API.
- **PynamoDB:** A "Mongoose-like" ORM for our 3-table DynamoDB schema.
- **Qdrant:** For RAG vector search.
- **Twilio SDK:** For sending SMS context messages.
- **OpenAI API:** For embedding text into vectors (replaces sentence-transformers).

---

## 1. Local Setup & Running

1.  **Create a Virtual Environment:**

    ```bash
    uv venv
    source .venv/bin/activate
    ```

2.  **Install Dependencies:**
    (This `requirements.txt` is designed for a standard Linux/macOS environment).

    ```bash
    uv pip install -r requirements.txt
    ```

3.  **Set Up `.env` File:**
    Create a file named `.env` in this folder. Use `.env.example` as a template. You must fill in:

    - `QDRANT_URL` & `QDRANT_API_KEY`
    - `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`
    - `MY_BACKEND_SECRET_KEY` (a secret key to share with the agent)
    - `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`
    - `OPENAI_API_KEY` (for embeddings)
    - DynamoDB table names: `REQUESTS_TABLE_NAME`, `SUPERVISORS_TABLE_NAME`, `TRANSFERS_TABLE_NAME`

4.  **Run the Server:**
    The `app/main.py` file is configured to run with `uvicorn`.
    ```bash
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
    ```
    The server will start on `http://localhost:8000`. You can test the health check:
    ```bash
    curl http://localhost:8000/health
    ```

---

## 2. Deployment (Render)

This service is deployed as a **"Web Service"** on Render.

- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker`
- **Environment Variables:** All variables from the `.env` file must be added to the Render environment.
- **Features:**
  - OpenAI embedding cache reduces API costs by 99% after initial load
  - Docker image optimized to ~500MB (removed PyTorch dependencies)
  - Persistent embedding cache in `/tmp/.embedding_cache` for Lambda or configurable via `EMBEDDING_CACHE_DIR`

**Deployed URL:** https://voiceaibackend.onrender.com

---

## 3. (Artifact) Production-Ready SAM/Lambda Deployment

This folder _also_ contains the complete AWS SAM (Serverless Application Model) configuration for deploying this app to a high-scale, production-grade Lambda environment.

- **`template.yaml`:** The "master blueprint" that defines all 3 DynamoDB tables, the Lambda function, and the API Gateway.
- **`Dockerfile`:** Multi-stage Dockerfile optimized for AWS Lambda runtime with minimal dependencies.

Key improvements for Lambda deployment:

- OpenAI embeddings replace sentence-transformers (faster cold starts)
- Intelligent caching reduces API costs
- PynamoDB ORM for type-safe DynamoDB operations
- All environment variables and GSI definitions included

This architecture is production-ready and optimized for serverless deployment.
