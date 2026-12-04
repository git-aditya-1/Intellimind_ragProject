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
- Displays retrieved report/page labels and checks generated citation IDs against them.
- Stores local chat history and recent conversation context.

## Technology stack

- Python 3 and Flask
- Ollama with `nomic-embed-text` and `qwen2.5:7b` by default
- NumPy, Requests, pdfplumber, and tqdm
- HTML, CSS, and vanilla JavaScript

## Architecture

```mermaid
flowchart TD
    PDF[Local annual-report PDFs] --> CacheCheck[Document fingerprint and model/settings cache check]
    CacheCheck -->|changed| Extract[ingest.py: pdfplumber text and tables]
    Extract --> Chunks[Page-bounded overlapping chunks with document, company, year, page and chunk ID]
    Chunks --> Embed[Ollama embedding model]
    Embed --> Store[Local processed JSON: embeddings and metadata]
    CacheCheck -->|unchanged: reuse| Store
    Query[Browser question and year selection] --> App[app.py: Flask chat endpoint]
    History[Local JSON conversation history] -->|recent turns and short follow-up context| App
    App --> Guards[pipeline.py and guardrails.py: input checks]
    Guards --> Filter[Company/year filtering and document injection checks]
    Store --> Filter
    Filter --> QueryEmbed[Ollama query embedding]
    QueryEmbed --> Rank[NumPy cosine scores, threshold and top-k]
    Rank --> Prompt[Evidence-only prompt and source IDs]
    Prompt --> Generate[rag.py: Ollama chat generation]
    Generate --> Stream[Stream answer to browser with source labels]
    Stream --> Validate[Post-stream citation ID validation and warning]
    Validate --> History
    Dataset[Evaluation questions, references and labelled sources] --> Eval[evaluate.py]
    Eval -->|live mode| Guards
    Prompt -->|live evaluation: nonstreamed answer| EvalAnswer[rag.py: Ollama chat]
    EvalAnswer --> Metrics[Label-based retrieval metrics and lexical heuristics]
    Dataset -->|fixture mode: supplied answer and context| Metrics
    Metrics --> Judge[Optional judge.py: configured Ollama model]
    Judge --> JSONCheck[Validate scores, explanations and evidence JSON]
    Metrics --> Report[Local individual results and aggregate report]
    JSONCheck --> Report
```

`ingest.py` checks the document fingerprint before extraction, then extracts text
and tables page by page, builds chunks, and stores embeddings in local JSON files.
Unchanged inputs skip extraction and embedding. `config.py` supplies paths, models, and retrieval
settings. `pipeline.py` is the active retrieval and prompt-building implementation.
`rag.py` supplies query embeddings and Ollama chat transport, alongside older
retrieval helpers that the current chat endpoint does not call.

`app.py` loads recent conversation turns, invokes retrieval, and streams generation
through the browser's JavaScript client. Source labels are sent in response headers.
After generation, citation-ID checks can append a warning and the completed turn
is saved locally. These checks occur after users have received streamed text.

`evaluate.py` can use supplied synthetic answers or invoke retrieval and nonstreaming
generation. It calculates labelled-source and lexical metrics, optionally calls
`judge.py`, and writes a JSON report. The evaluation path does not use browser
sessions or persist chat history. Judge latency includes its request and validation.

### Files

```text
IntelliMine-main/
|-- app.py                 # Flask server and API routes
|-- config.py              # Paths, models, and retrieval settings
|-- ingest.py              # PDF extraction, chunking, and embedding
|-- rag.py                 # Ollama transport and legacy retrieval helpers
|-- pipeline.py            # Active metadata filtering, retrieval and prompts
|-- guardrails.py          # Input rules and citation-ID checks
|-- evaluate.py            # Fixture/live evaluation and reports
|-- judge.py               # Optional Ollama judge and JSON validation
|-- evaluation/examples.json # Synthetic evaluation fixture
|-- tests/                 # Unit tests with mocked services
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
- Access to an [Ollama](https://ollama.com/) server with the required models for ingestion, application responses, and live judging (localhost by default)
- Enough disk space and memory for the selected reports and models

Mocked unit tests and the default synthetic heuristic evaluation run without
Ollama once the Python dependencies are installed. The application needs an
Ollama embedding model for queries and a chat model for responses. The live judge
needs an Ollama server with the configured judge model. The documentation example
below can be read without installing or running Ollama.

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
| `FLASK_SECRET_KEY` | Random value generated on startup | Signs Flask session data; set a stable random value to retain sessions across restarts. |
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

The built-in Flask server binds to localhost with debug disabled. It is intended for local development.

## Retrieval, guardrails, and conversation behavior

`pipeline.py` implements the active chat retrieval path using NumPy cosine similarity.
Company codes mentioned in a question and financial years filter the candidate records.
Explicit years in a question take precedence over the sidebar selection, enabling
cross-year comparisons. The API also accepts a `company` field. `TOP_K` defaults
to 12 and `MIN_SIMILARITY` to 0.3. Calibrate these settings against your reports.
The threshold is a retrieval score, not a probability of correctness.

Ingestion retains document filenames, years, company codes, page numbers, and
chunk IDs. Chunks stay within pages. A SHA-256 fingerprint plus model and chunk
settings allows unchanged documents to reuse embeddings. Completed caches are
replaced atomically. Legacy caches remain readable with page labels marked
unavailable; re-ingest them to obtain page metadata. Extraction failures preserve
the previous cache and are reported by the ingestion command.

`guardrails.py` rejects common instruction-override patterns and a small set of
clearly unrelated topics. Retrieved chunks matching injection rules are excluded.
Prompts require evidence-only answers, insufficient-evidence acknowledgments,
and citations such as `[S1]`. Citation IDs are checked after streaming finishes.
Invalid or missing IDs produce a visible warning. This check does not verify that
each claim follows from a cited passage, or detect every invented page reference.
Rule-based injection and scope checks can miss attacks and reject legitimate text.

Conversation IDs are stored in Flask sessions before streaming begins. Recent
turns are loaded from local history and supplied to the model. Short follow-ups
also include the previous question during retrieval. Set a stable, random
`FLASK_SECRET_KEY` to retain sessions across server restarts. History currently
uses a single local JSON file and is intended for one local user and one process.

## Evaluation and tests

### Optional local LLM judge

Enable `--judge` to request an Ollama assessment of answer faithfulness, answer
relevance, correctness against an optional reference, and citation support.
The judge receives the question, answer, retrieved context, source-ID metadata,
and reference answer. It assesses whether cited passages support associated claims.
All input fields are explicitly treated as untrusted data in the system prompt.
This instruction does not guarantee resistance to prompt injection.

Each metric returns a score, explanation, and evidence array. The ordinal scale is
0 (completely unsupported, incorrect, or unresponsive), 1 (mostly deficient),
2 (mixed or partially supported), 3 (mostly supported with minor gaps), and
4 (fully supported). Correctness is null without a reference. Citation support
may be null for answers without factual claims requiring citations. Missing
citations on factual claims and unknown citation IDs are instructed to score 0.
Evidence entries contain short quotations or descriptions of missing evidence.
Evidence is model-generated and requires human review.

The request uses Ollama's JSON schema format and temperature zero; repeatability depends on the model and runtime.
The application validates keys, integer score ranges, applicability, explanations,
and evidence arrays. Malformed output is marked failed. Timeouts, service errors,
and unavailable models are marked unavailable. Failed cases have no scores and
are excluded from score averages, with failure counts included in the summary.

From Windows PowerShell, with the project's virtual environment active:

```powershell
Set-Location 'W:\RAG\IntelliMine-main'
ollama pull qwen2.5:7b
ollama serve
```

Run evaluation in another PowerShell terminal:

```powershell
Set-Location 'W:\RAG\IntelliMine-main'
.\.venv\Scripts\Activate.ps1
python evaluate.py --judge --judge-model qwen2.5:7b --judge-timeout 120
python evaluate.py --live --judge --judge-model qwen2.5:7b --dataset evaluation/examples.json
python -m unittest discover -s tests -v
```

The first evaluation command judges the synthetic fixture answer. For the live
command, first ingest reports and replace the example dataset with reviewed
questions, reference answers, and expected chunk IDs from your documents.
Fixture cases may supply a `citations` array with source `id`, `code`, and `label`
fields and matching `[S1]` labels in `context`. Omitted citations let the judge
assess the answer's missing citation support. `reference` and `expected_sources`
are optional. Unlabelled retrieval metrics are reported as null.

Configure `JUDGE_MODEL`, `JUDGE_HOST`, and `JUDGE_TIMEOUT` in the shell, or use
`--judge-model`, `--judge-host`, and `--judge-timeout`. Defaults use the configured
chat model and Ollama host, with a 120-second request timeout. The timeout applies
to connection/read operations, rather than a strict total wall-clock deadline.
No paid API or API key is required. A remote judge host transmits the entire
evaluation input, including document context, to that host.

The JSON report contains individual answers, context, citations, assessments,
and aggregate means with applicable-case counts. Judge request/validation latency
is separate from live RAG retrieval/generation latency. Aggregate judge latency
includes attempted failed requests. Reports can contain confidential text; keep
them local. The default report path is ignored by Git.

LLM judge scores are automated assessments, not ground-truth measurements.
Judges can be biased, make mistakes, and agree with unsupported answers, especially
when the generator and judge use the same model. Scores are ordinal; means are
convenient summaries, not calibrated probabilities. Retrieval precision and recall
continue to use labelled source IDs independently of judge opinions.

```powershell
python -m unittest discover -s tests -v
python evaluate.py
python evaluate.py --live --dataset evaluation/examples.json
```

The bundled dataset is explicitly synthetic. Default evaluation checks metric
calculations using supplied fixture answers; it does not call a model. Replace
the questions, reference answers, and expected chunk IDs with manually reviewed
labels for your own reports before running `--live`. Live evaluation invokes
retrieval and Ollama generation and reports unavailable prerequisites gracefully.
The readable JSON report is written to `evaluation/report.json` and ignored by Git.

Context precision measures the fraction of retrieved chunk IDs labeled relevant.
Retrieval recall measures the fraction of expected IDs retrieved. Faithfulness
uses answer-token overlap with context, and accuracy uses reference-token recall.
These lexical approximations do not establish factual correctness, entailment,
correct units, or valid arithmetic. Human review remains necessary. Live latency
times retrieval plus full answer generation; fixture timing measures only metric
calculation is not reported as pipeline latency. No real-document quality or model latency benchmark has been established.

### Illustrative example — mocked output

This simulated example uses synthetic financial data. The answer and mocked judge
output were authored for documentation and were never produced by a running model.
They do not represent measured performance on real financial reports or evidence
of judge reliability. No live Ollama run is required to use this illustration.
The output matches the metric payload validated by `judge.py`: each metric has
an integer score, an explanation, and a nonempty evidence array. Actual evaluation
reports wrap this payload under `judge.metrics` with status, model, and latency.

- Question: What was Example Mining's revenue in FY 2023-24?
- Retrieved context: `[S1] Example Mining annual report, FY 2023-24, page 5: Revenue was 100 million INR.`
- Answer under evaluation: `Revenue was 100 million INR in FY 2023-24 [S1].`
- Reference answer: `Example Mining reported revenue of 100 million INR in FY 2023-24.`
- Citation metadata: `{"id":"S1","document":"ExampleMining.pdf","page":5}`

The hypothetical score of 4 is the maximum on the implemented 0–4 scale and
means fully supported for the relevant metric. The scores remain on that ordinal
scale; no percentage accuracy is inferred.

Mocked metric payload:

```json
{
  "faithfulness": {"score": 4, "explanation": "The revenue claim matches the supplied passage.", "evidence": ["[S1] Revenue was 100 million INR."]},
  "relevance": {"score": 4, "explanation": "The answer supplies the requested revenue and year.", "evidence": ["Question asks for FY 2023-24 revenue; answer supplies that figure."]},
  "correctness": {"score": 4, "explanation": "The amount, currency and year agree with the reference.", "evidence": ["Reference and answer both state 100 million INR in FY 2023-24."]},
  "citation_support": {"score": 4, "explanation": "The adjacent S1 citation contains the revenue figure.", "evidence": ["[S1] Example Mining annual report, FY 2023-24, page 5."]}
}
```

### Observed verification results

The following results were observed locally on December 4, 2026. The dataset was
`evaluation/examples.json`, containing one synthetic case. Mocked tests replace
HTTP responses with predetermined values and verify application behavior. They
provide no measurement of a model's judgment quality.

The actual verification outcome was **9 tests passed**. Live judge inference was
unavailable because Ollama was unreachable. Ollama has since been removed from the
development computer due to hardware constraints; successful live judging remains
pending access to a suitable server and model. The simulated example above is
separate from these observed verification results.

To run only checks that require no Ollama service, use PowerShell with the project's
Python environment activated:

```powershell
Set-Location 'W:\RAG\IntelliMine-main'
python -m unittest discover -s tests -v
python evaluate.py
```

| Command | Actual result |
|---|---|
| `python -B -m unittest discover -s tests -v` | 9 tests passed in 0.046 seconds, including mocked judge validation and service failures. |
| `python -B evaluate.py` | Synthetic fixture context precision, retrieval recall, token-overlap faithfulness and reference-token recall were each 1.0. No model called; RAG latency null. |
| `python -B evaluate.py --judge --judge-model qwen2.5:7b --judge-timeout 1` | Judge unavailable, ConnectTimeout; request latency 2.013 seconds; no judge scores. |
| `python -B evaluate.py --judge --judge-host http://localhost:11434 --judge-model qwen2.5:7b --judge-timeout 3` | Retried outside the network sandbox: ConnectionError; request latency 4.083 seconds; no judge scores. |

The last run attempted the configured `qwen2.5:7b` model, but service access failed
before model availability could be verified. The recorded time is failed-request
latency. Real judge scores, successful model inference latency, and full RAG
evaluation against real reports remain pending. No PDFs or processed reports were
present during this verification. The synthetic scores above are fixture checks.

Example questions include "What was MCL revenue in 2023-24?", "Compare MCL revenue
in 2022-23 and 2023-24", and "What does the report say about operating costs?".
Answers depend on the reports you ingest. OCR, robust adversarial detection,
claim-level citation verification, and production concurrency remain future work.

## Data and privacy

Document text, embeddings, model requests, and chat history stay on the machine when Ollama is hosted locally. The application sends prompts to the URL configured by `OLLAMA_HOST`; using a remote URL changes that privacy boundary. Report PDFs may have copyright or distribution restrictions, so they are not included in this repository.

## Screenshots

No application screenshots are currently included in the repository.

## Planned improvements

- Expand integration tests with real reports and local model outputs.
- Add OCR support for scanned pages without extractable text.
- Add a production deployment configuration.
- Add claim-level citation entailment checks.

## Author

Aditya Kumar
