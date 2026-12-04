"""
Central configuration for IntelliMine — Coal India AI Analyst.
PDF structure: data/pdfs/YYYY-YY/SUBSIDIARY.pdf
"""

import os
import glob

BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
PDF_DIR       = os.path.join(BASE_DIR, "data", "pdfs")
PROCESSED_DIR = os.path.join(BASE_DIR, "data", "processed")
HISTORY_FILE  = os.path.join(BASE_DIR, "data", "chat_history.json")

SUBSIDIARIES = {
    "ECL":    "Eastern Coalfields Limited",
    "BCCL":   "Bharat Coking Coal Limited",
    "CCL":    "Central Coalfields Limited",
    "WCL":    "Western Coalfields Limited",
    "SECL":   "South Eastern Coalfields Limited",
    "NCL":    "Northern Coalfields Limited",
    "MCL":    "Mahanadi Coalfields Limited",
    "CMPDIL": "Central Mine Planning & Design Institute Limited",
    "CIL":    "Coal India Limited",
}

# ---- Ollama settings ----
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
CHAT_MODEL  = os.environ.get("CHAT_MODEL",  "qwen2.5:7b")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "nomic-embed-text")

# ---- Chunking ----
CHUNK_SIZE    = 1200
CHUNK_OVERLAP = 200

# ---- Retrieval ----
CHUNKS_PER_SUBSIDIARY = 5
TOP_K = int(os.environ.get('TOP_K', '12'))
MIN_SIMILARITY = float(os.environ.get('MIN_SIMILARITY', '0.3'))

# ---- Response ----
MAX_RESPONSE_TOKENS = 2048
KEEP_ALIVE          = "30m"


def get_available_years():
    """
    Scan data/pdfs/ for year folders like 2015-16, 2016-17 etc.
    Returns sorted list of year strings.
    """
    years = []
    if not os.path.exists(PDF_DIR):
        return years
    for entry in os.listdir(PDF_DIR):
        full = os.path.join(PDF_DIR, entry)
        if os.path.isdir(full) and _is_year_folder(entry):
            years.append(entry)
    return sorted(years)


def _is_year_folder(name: str) -> bool:
    """Check if folder name looks like a financial year e.g. 2015-16."""
    import re
    return bool(re.match(r'^\d{4}-\d{2}$', name))


def get_available_pdfs():
    """
    Scan all year folders and return list of (year, source, pdf_path).
    source is the PDF name without extension e.g. ECL, CIL, MCL.
    """
    result = []
    for year in get_available_years():
        year_dir = os.path.join(PDF_DIR, year)
        for f in os.listdir(year_dir):
            if f.lower().endswith(".pdf"):
                source   = os.path.splitext(f)[0].upper()
                pdf_path = os.path.join(year_dir, f)
                result.append((year, source, pdf_path))
    return result


def get_file_key(year: str, source: str) -> str:
    """Build the processed file key e.g. ECL_2015-16 or CIL_2022-23."""
    return f"{source}_{year}"


def get_ingested_keys():
    """Return all processed file keys that have JSON files."""
    keys = []
    if not os.path.exists(PROCESSED_DIR):
        return keys
    for f in os.listdir(PROCESSED_DIR):
        if f.endswith(".json"):
            keys.append(f[:-5])   # strip .json
    return sorted(keys)


def get_ingested_years():
    """Return unique years that have at least one ingested file."""
    years = set()
    for key in get_ingested_keys():
        parts = key.split("_")
        if len(parts) == 2 and _is_year_folder(parts[1]):
            years.add(parts[1])
    return sorted(years)


def get_ingested_sources_for_year(year: str):
    """Return which sources (ECL, CIL etc.) are ingested for a given year."""
    sources = []
    for key in get_ingested_keys():
        parts = key.split("_")
        if len(parts) == 2 and parts[1] == year:
            sources.append(parts[0])
    return sources
