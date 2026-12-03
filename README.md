# IntelliMine

IntelliMine is a local retrieval-augmented generation (RAG) web application for asking questions about Coal India Limited and subsidiary annual reports. It extracts text and tables from reports, creates embeddings through a locally running Ollama instance, retrieves relevant passages, and streams a grounded answer to a Flask web interface.

The repository contains the application code only. Annual-report PDFs, generated embeddings, and chat history remain local and are excluded from Git.

## Key features

- Ingests annual-report PDFs organized by financial year and company.
- Extracts page text and tables with `pdfplumber`.
- Generates and stores embeddings locally using Ollama.
- Retrieves relevant report chunks with NumPy cosine similarity; no vector database is required.
- Supports year-filtered and cross-report questions.
- Streams responses from a configurable Ollama chat model.
- Displays cited report sources and an estimated PDF/model contribution indicator.
- Stores local chat history and recent conversation context.

## Technology stack

- Python 3 and Flask
- Ollama with `nomic-embed-text` and `qwen2.5:7b` by default
- NumPy, Requests, pdfplumber, and tqdm
- HTML, CSS, and vanilla JavaScript

## Project structure

```text
IntelliMine-main/
|-- app.py                 # Flask server and API routes
|-- config.py              # Paths, models, and retrieval settings
|-- ingest.py              # PDF extraction, chunking, and embedding
|-- rag.py                 # Retrieval, prompts, streaming, and scoring
|-- requirements.txt       # Python dependencies
|-- templates/
|   `-- index.html         # Web interface
|-- static/
|   |-- cil_logo.jpg
|   |-- script.js
|   `-- style.css
`-- data/
    |-- pdfs/              # Local reports grouped by financial year
    `-- processed/         # Generated embedding JSON files
```

## Prerequisites

- Python 3.9 or newer
- [Ollama](https://ollama.com/) installed and running locally
- Enough disk space and memory for the selected reports and models

Pull the default models:

```powershell
ollama pull nomic-embed-text
ollama pull qwen2.5:7b
```

## Installation

From PowerShell in the project directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Environment configuration

| Variable | Default | Purpose |
|---|---|---|
| `FLASK_SECRET_KEY` | Development fallback in `app.py` | Signs Flask session data; set a strong random value for shared or deployed use. |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server URL. |
| `CHAT_MODEL` | `qwen2.5:7b` | Model used to generate answers. |
| `EMBED_MODEL` | `nomic-embed-text` | Model used for document and query embeddings. |

`.env.example` is a reference only; the application does not automatically load `.env` files. Set values in PowerShell when needed:

```powershell
$env:FLASK_SECRET_KEY = "replace-with-your-own-random-value"
```

Never commit a populated `.env` file.

## Add and ingest reports

Place PDF files under a financial-year directory. Use a supported company code as the filename, such as `CIL`, `ECL`, `BCCL`, `CCL`, `WCL`, `SECL`, `NCL`, `MCL`, or `CMPDIL`:

```text
data/pdfs/2023-24/CIL.pdf
data/pdfs/2023-24/MCL.pdf
```

Ensure Ollama is running, then process all available reports:

```powershell
python ingest.py
```

The command also accepts financial years and company codes as filters:

```powershell
python ingest.py 2023-24
python ingest.py MCL 2023-24
```

Generated files are written to `data/processed/` and ignored by Git because they can be large and are reproducible from the reports.

## Run the application

```powershell
python app.py
```

Open [http://localhost:5000](http://localhost:5000). Select a year or all available years, enter a question, and review the streamed answer and listed report sources. At least one report must be ingested before questions can be answered.

The built-in Flask server runs in debug mode and is intended for local development, not production deployment.

## Data and privacy

Document text, embeddings, model requests, and chat history stay on the machine when Ollama is hosted locally. The application sends prompts to the URL configured by `OLLAMA_HOST`; using a remote URL changes that privacy boundary. Report PDFs may have copyright or distribution restrictions, so they are not included in this repository.

## Screenshots

No application screenshots are currently included in the repository.

## Planned improvements

- Add automated unit and integration tests.
- Add OCR support for scanned pages without extractable text.
- Add a production deployment configuration.
- Expose page numbers alongside each cited source.

## Author

Aditya Kumar
