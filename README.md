# Generative AI Knowledge Assistant

A full-stack, document-grounded knowledge assistant and multimodal image analyzer powered by **FastAPI**, **SQLite**, **PyMuPDF**, **Scikit-learn TF-IDF**, and the **Google Gen AI SDK (`google-genai`)**.

---

## Key Features

- **Home Dashboard & Unified Workspace**: Dark-navy Google Cloud-inspired UI with 5 pages (`Home`, `Document Upload`, `Chat History`, `Settings`, `About`).
- **PDF Upload & Page-Aware Chunking**: Validates PDF files, stores them securely outside public web paths, extracts text and page numbers with PyMuPDF, and chunks text with overlap into SQLite.
- **Document-Grounded RAG Chatbot**: Uses TF-IDF + cosine similarity to retrieve relevant chunks (filtered by active document or across all documents), sends grounded context to Gemini, and returns answers with document and page citations.
- **Multi-Mode Summarization & Full Report**: Generates short summaries, detailed summaries, key points, definitions, conclusions, and full Markdown reports (with chunk-based map-reduce summarization for large PDFs).
- **Multimodal Image Analysis**: Supports JPG, JPEG, and PNG uploads, validates image integrity via Pillow, previews images, and sends image bytes + prompts to Gemini.
- **Persistent Chat History**: Stores conversations, messages, citations, and message feedback (like/dislike) in SQLite.

---

## Project Structure

```text
genai-knowledge-assistant/
├── app/
│   ├── main.py
│   ├── api/
│   │   ├── documents.py
│   │   ├── chat.py
│   │   ├── summarize.py
│   │   ├── images.py
│   │   ├── history.py
│   │   └── settings.py
│   ├── core/
│   │   ├── config.py
│   │   └── database.py
│   ├── models/
│   │   ├── document.py
│   │   ├── conversation.py
│   │   └── message.py
│   ├── schemas/
│   └── services/
│       ├── gemini_service.py
│       ├── document_service.py
│       ├── pdf_extractor.py
│       ├── chunker.py
│       ├── retriever.py
│       ├── rag_service.py
│       ├── summarizer.py
│       ├── image_service.py
│       └── storage_service.py
├── frontend/
│   ├── index.html
│   ├── style.css
│   ├── app.js
│   └── assets/
│       └── brain-circuit.svg
├── data/
│   └── uploads/
├── tests/
├── .env.example
├── .gitignore
├── requirements.txt
├── Dockerfile
└── README.md
```

---

## Setup & Installation

### 1. Create and Activate a Virtual Environment

**Windows (PowerShell):**
```powershell
cd genai-knowledge-assistant
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
cd genai-knowledge-assistant
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Obtain a Free Gemini API Key

1. Visit **Google AI Studio**: https://aistudio.google.com/
2. Sign in with your Google account.
3. Click **Get API key** -> **Create API key**.
4. Copy the generated key (starts with `AIza...`).

### 3. Configure Environment Variables

Copy `.env.example` to `.env` and add your API key:

```powershell
Copy-Item .env.example .env
```

Edit `.env`:
```env
APP_ENV=development
GEMINI_API_KEY=your_actual_ai_studio_api_key
GEMINI_MODEL=gemini-2.5-flash-lite
GEMINI_FALLBACK_MODELS=gemini-3.1-flash-lite-preview,gemini-3.5-flash-lite,gemini-flash-lite-latest
DATABASE_URL=sqlite:///./data/assistant.db
STORAGE_BACKEND=local
MAX_UPLOAD_SIZE_MB=15
```

> Never commit `.env` or expose `GEMINI_API_KEY` in frontend code.

---

## Running the Application

Start the FastAPI server with Uvicorn:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Then open your browser:
- **Web App**: http://127.0.0.1:8000/
- **Interactive API Docs (Swagger UI)**: http://127.0.0.1:8000/docs
- **Health Check**: http://127.0.0.1:8000/health

---

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | Serve frontend application |
| `GET` | `/health` | Database & Gemini configuration health status |
| `POST` | `/api/documents/upload` | Upload, validate, extract, chunk, and summarize a PDF |
| `GET` | `/api/documents` | List uploaded documents |
| `GET` | `/api/documents/{document_id}` | Get document metadata and extracted chunks |
| `DELETE` | `/api/documents/{document_id}` | Delete a document, its chunks, and stored file |
| `DELETE` | `/api/documents` | Clear all uploaded documents |
| `POST` | `/api/chat` | Ask a RAG question grounded in uploaded documents |
| `GET` | `/api/chat/history` | Get messages for a conversation |
| `POST` | `/api/chat/messages/{message_id}/feedback` | Record like/dislike feedback |
| `POST` | `/api/summarize/{document_id}` | Generate short, detailed, key points, definitions, conclusions, or full report |
| `POST` | `/api/images/analyze` | Analyze JPG/JPEG/PNG image with Gemini multimodal API |
| `GET` | `/api/history` | List saved conversations |
| `GET` | `/api/history/{conversation_id}` | Load a specific conversation |
| `DELETE` | `/api/history/{conversation_id}` | Delete a conversation |
| `DELETE` | `/api/history` | Clear all chat history |
| `GET` | `/api/settings` | Non-secret app & model settings |

---

## Running Automated Tests

Automated tests mock Gemini network calls so the test suite executes fast and offline:

```powershell
python -m pytest -v
```

---

## Optional Google Cloud Run Deployment

By default, the app runs 100% locally without paid Google Cloud resources. If you choose to deploy later:

1. **Build & Push Container:**
   ```bash
   gcloud builds submit --tag gcr.io/YOUR_PROJECT_ID/genai-knowledge-assistant
   ```
2. **Deploy to Cloud Run:**
   ```bash
   gcloud run deploy genai-knowledge-assistant \
     --image gcr.io/YOUR_PROJECT_ID/genai-knowledge-assistant \
     --platform managed \
     --region us-central1 \
     --allow-unauthenticated \
     --set-env-vars APP_ENV=production,GEMINI_MODEL=gemini-2.5-flash-lite \
     --set-secrets GEMINI_API_KEY=GEMINI_API_KEY:latest
   ```
3. **Optional Adapters**: Set `STORAGE_BACKEND=gcs` (`GCS_BUCKET_NAME=...`), `DATABASE_URL=postgresql+psycopg2://...` (Cloud SQL), or `USE_SECRET_MANAGER=true` (`GCP_PROJECT_ID=...`).
