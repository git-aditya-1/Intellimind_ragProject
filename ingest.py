"""
ingest.py
---------
Scans data/pdfs/YYYY-YY/ folders and processes each PDF.
Output: data/processed/SOURCE_YEAR.json e.g. ECL_2015-16.json

Run:
    python ingest.py                     # process everything
    python ingest.py 2022-23             # process one year folder only
    python ingest.py 2022-23 2023-24     # process multiple years
    python ingest.py ECL 2022-23         # process ECL from 2022-23 only
"""

import os
import sys
import json
import time
import hashlib
import tempfile
import requests
import pdfplumber
from tqdm import tqdm

import config


# ---------------------------------------------------------- PDF extraction --

def table_to_text(table) -> str:
    """Convert pdfplumber table to clean labeled rows."""
    if not table:
        return ""
    cleaned = []
    for row in table:
        cleaned.append([(cell or "").strip().replace("\n", " ") for cell in row])

    header    = cleaned[0]
    has_header = any(h for h in header)
    body      = cleaned[1:] if has_header else cleaned

    lines = []
    for row in body:
        if not any(row):
            continue
        if has_header:
            pairs = [
                f"{header[i] or f'col{i+1}'}: {val}"
                for i, val in enumerate(row) if val
            ]
        else:
            pairs = [v for v in row if v]
        if pairs:
            lines.append(" | ".join(pairs))
    return "\n".join(lines)


def extract_text_from_pdf(pdf_path: str, year: str, source: str) -> str:
    """
    Extract text + tables from every page.
    Tags each page with year and source so retrieval knows which report it came from.
    """
    pages_text = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            text       = page.extract_text() or ""
            page_block = (
                f"\n--- {source} Annual Report FY {year} | Page {i + 1} ---\n{text}"
            )
            try:
                tables = page.extract_tables()
            except Exception:
                tables = []
            for t_idx, table in enumerate(tables):
                table_text = table_to_text(table)
                if table_text:
                    page_block += (
                        f"\n\n[Table {t_idx + 1} | {source} FY {year} | Page {i + 1}]\n"
                        f"{table_text}"
                    )
            pages_text.append(page_block)
    return "\n".join(pages_text)


def chunk_text(text: str, chunk_size: int, overlap: int):
    """Sliding-window character chunker."""
    if not 0 <= overlap < chunk_size:
        raise ValueError('Chunk overlap must be nonnegative and smaller than chunk size.')
    chunks = []
    start  = 0
    length = len(text)
    while start < length:
        end   = min(start + chunk_size, length)
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == length:
            break
        start = end - overlap
    return chunks


def get_embedding(text: str, retries: int = 3):
    """Get embedding vector from local Ollama."""
    url      = f"{config.OLLAMA_HOST}/api/embeddings"
    payload  = {"model": config.EMBED_MODEL, "prompt": text}
    last_err = None
    for attempt in range(retries):
        try:
            resp = requests.post(url, json=payload, timeout=120)
            resp.raise_for_status()
            return resp.json()["embedding"]
        except Exception as e:
            last_err = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(
        f"Embedding failed after {retries} attempts. "
        f"Is Ollama running at {config.OLLAMA_HOST}? Error: {last_err}"
    )


# ----------------------------------------------------------- process one file

def process_one(year: str, source: str, pdf_path: str):
    """Process a single PDF and save to processed/SOURCE_YEAR.json."""
    file_key = config.get_file_key(year, source)
    out_path = os.path.join(config.PROCESSED_DIR, f"{file_key}.json")

    print(f"\n=== {source} — FY {year} ===")
    print(f"  PDF: {pdf_path}")
    print("  Extracting text and tables...")

    with open(pdf_path, 'rb') as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    signature = f'{digest}:{config.EMBED_MODEL}:{config.CHUNK_SIZE}:{config.CHUNK_OVERLAP}:v2'
    if os.path.exists(out_path):
        with open(out_path, encoding='utf-8') as handle:
            previous = json.load(handle)
        if previous and all(r.get('signature') == signature for r in previous):
            print('  Unchanged document and settings; using cached embeddings.')
            return
    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            text = page.extract_text() or ''
            tables = '\n'.join(table_to_text(t) for t in page.extract_tables())
            content = (text + '\n' + tables).strip()
            if content:
                pages.append((number, content))
    if not pages:
        raise ValueError('No extractable text or tables. Scanned PDFs require OCR.')

    print("  Chunking...")
    chunks = [(page, chunk) for page, text in pages
              for chunk in chunk_text(text, config.CHUNK_SIZE, config.CHUNK_OVERLAP)]
    print(f"  {len(chunks)} chunks.")

    print("  Embedding (may take a while)...")
    records = []
    for index, (page, chunk) in enumerate(tqdm(chunks, desc=f"  {source} {year}")):
        embedding = get_embedding(chunk)
        records.append({
            "text":      chunk,
            "embedding": embedding,
            "source":    source,
            "year":      year,
            "file_key":  file_key,
            'page': page,
            'document': os.path.basename(pdf_path),
            'chunk_id': f'{file_key}:{page}:{index}',
            'signature': signature,
        })

    os.makedirs(config.PROCESSED_DIR, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=config.PROCESSED_DIR, delete=False, suffix='.tmp') as f:
        json.dump(records, f)
        temporary = f.name
    os.replace(temporary, out_path)
    print(f"  Saved -> {out_path}")


# -------------------------------------------------------------------- main --

def main():
    args = sys.argv[1:]

    # Build full list of available PDFs
    available = config.get_available_pdfs()

    if not available:
        print(f"No PDFs found in {config.PDF_DIR}")
        print("Make sure your folder structure is data/pdfs/YYYY-YY/SOURCE.pdf")
        sys.exit(1)

    if not args:
        # Process everything
        targets = available

    else:
        # Filter by year and/or source from command line args
        year_args   = [a for a in args if config._is_year_folder(a)]
        source_args = [a.upper() for a in args if not config._is_year_folder(a)]

        targets = []
        for year, source, pdf_path in available:
            year_match   = (not year_args)   or (year in year_args)
            source_match = (not source_args) or (source in source_args)
            if year_match and source_match:
                targets.append((year, source, pdf_path))

        if not targets:
            print(f"No matching PDFs found for args: {args}")
            sys.exit(1)

    print(f"\nWill process {len(targets)} PDF(s):")
    for year, source, pdf_path in targets:
        print(f"  {source} FY {year}  →  {pdf_path}")
    print()

    for year, source, pdf_path in targets:
        try:
            process_one(year, source, pdf_path)
        except Exception as e:
            print(f"  ERROR processing {source} {year}: {e}")
            continue

    print("\nIngestion complete. Run: python app.py")


if __name__ == "__main__":
    main()
