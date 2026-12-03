"""
rag.py
------
Smart hybrid RAG — reads from SOURCE_YEAR.json processed files.
Factual/comparison → strict PDF only.
Suggestion/advisory → PDF data + model knowledge.
PDF% calculated server-side via number overlap.
"""

import os
import re
import json
import functools
import numpy as np
import requests

import config


# ------------------------------------------------------------------ loading --

@functools.lru_cache(maxsize=None)
def _load_processed(file_key: str):
    """Load and cache chunks + normalised embeddings for one file."""
    path = os.path.join(config.PROCESSED_DIR, f"{file_key}.json")
    if not os.path.exists(path):
        return None, None
    with open(path, "r", encoding="utf-8") as f:
        records = json.load(f)
    texts      = [r["text"] for r in records]
    source     = records[0].get("source", "") if records else ""
    year       = records[0].get("year", "")   if records else ""
    embeddings = np.array([r["embedding"] for r in records], dtype=np.float32)
    norms      = np.linalg.norm(embeddings, axis=1, keepdims=True)
    norms[norms == 0] = 1e-8
    return texts, embeddings / norms


def get_all_ingested_keys():
    """Return all file keys that have processed JSON files."""
    return config.get_ingested_keys()


def ingested_subsidiaries():
    """Return unique subsidiary codes that have any ingested file."""
    codes = set()
    for key in get_all_ingested_keys():
        parts = key.split("_")
        if len(parts) == 2:
            source = parts[0]
            if source in config.SUBSIDIARIES and source != "CIL":
                codes.add(source)
    return sorted(codes)


# --------------------------------------------------------- question type ----

SUGGESTION_PATTERNS = [
    r'\bhow\s+to\b', r'\bhow\s+can\b', r'\bhow\s+should\b',
    r'\bwhat\s+should\b', r'\bwhat\s+can\b',
    r'\bsuggestion[s]?\b', r'\brecommend(ation)?[s]?\b',
    r'\badvice\b', r'\badvise\b', r'\bstrateg(y|ies)\b',
    r'\bimprove\b', r'\bimprovement[s]?\b', r'\bovercome\b',
    r'\bsolve\b', r'\bfix\b', r'\bboost\b',
    r'\bmake\s+.+\s+profitable\b', r'\bmake\s+.+\s+better\b',
    r'\bways\s+to\b', r'\bsteps\s+to\b',
    r'\bwhat\s+measures\b', r'\bwhat\s+steps\b', r'\bwhat\s+actions\b',
]

COMPARISON_PATTERNS = [
    r'\bcompare\b', r'\bcomparison\b', r'\bvs\b', r'\bversus\b',
    r'\bbetter\s+than\b', r'\bbest\s+among\b',
    r'\bwhich\s+is\s+better\b', r'\bwhich\s+is\s+best\b',
    r'\bdifference\b', r'\brank(ing)?\b',
]


def classify_question(question: str) -> str:
    q = question.lower()
    for p in COMPARISON_PATTERNS:
        if re.search(p, q):
            return "comparison"
    for p in SUGGESTION_PATTERNS:
        if re.search(p, q):
            return "suggestion"
    return "factual"


# --------------------------------------------------------------- embedding --

def embed_query(query: str) -> np.ndarray:
    url  = f"{config.OLLAMA_HOST}/api/embeddings"
    resp = requests.post(
        url, json={"model": config.EMBED_MODEL, "prompt": query}, timeout=60
    )
    resp.raise_for_status()
    vec  = np.array(resp.json()["embedding"], dtype=np.float32)
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 0 else vec


# --------------------------------------------------------------- detection --

def detect_mentioned_subsidiaries(question: str):
    """Detect subsidiary/CIL codes mentioned in the question."""
    mentioned = []
    q_upper   = question.upper()
    for code in config.SUBSIDIARIES:
        if re.search(rf'\b{re.escape(code)}\b', q_upper):
            mentioned.append(code)
    return mentioned


def detect_mentioned_years(question: str):
    """Detect financial years like 2017-18 mentioned in the question."""
    return re.findall(r'\b(\d{4}-\d{2})\b', question)


# --------------------------------------------------------------- retrieval --

def get_search_keys(year_filter: str, mentioned_subs: list,
                    mentioned_years: list) -> list:
    """
    Decide which file keys to search based on:
    - year_filter from UI sidebar (e.g. "2022-23" or "all")
    - subsidiaries mentioned in question
    - years mentioned in question text
    """
    all_keys = get_all_ingested_keys()

    if year_filter and year_filter != "all":
        # Only search files from that specific year
        keys = [k for k in all_keys if k.endswith(f"_{year_filter}")]
    else:
        keys = list(all_keys)

    # If specific years mentioned in question, add those year files too
    for year in mentioned_years:
        for k in all_keys:
            if k.endswith(f"_{year}") and k not in keys:
                keys.append(k)

    return keys


def retrieve_chunks(query: str, year_filter: str = "all",
                    chunks_per: int = None) -> list:
    """
    Retrieve relevant chunks from appropriate files.
    Returns list of (score, file_key, source, year, text).
    Mentioned subsidiaries and mentioned years get score boost.
    """
    chunks_per      = chunks_per or config.CHUNKS_PER_SUBSIDIARY
    q_vec           = embed_query(query)
    mentioned_subs  = detect_mentioned_subsidiaries(query)
    mentioned_years = detect_mentioned_years(query)
    search_keys     = get_search_keys(year_filter, mentioned_subs, mentioned_years)

    all_chunks = []

    for key in search_keys:
        texts, normalized = _load_processed(key)
        if texts is None:
            continue

        parts  = key.split("_")
        source = parts[0] if len(parts) == 2 else key
        year   = parts[1] if len(parts) == 2 else ""

        sims = normalized @ q_vec

        # Boost score if subsidiary or year is explicitly mentioned
        is_mentioned_sub  = source in mentioned_subs
        is_mentioned_year = year in mentioned_years
        is_boosted        = is_mentioned_sub or is_mentioned_year

        if is_boosted:
            top_k   = min(chunks_per * 2, len(texts))
            top_idx = np.argsort(-sims)[:top_k]
            for idx in top_idx:
                all_chunks.append((float(sims[idx]) + 0.3, key, source, year, texts[idx]))
        else:
            # Reduce non-mentioned when specific ones are asked about
            top_k = max(1, chunks_per // 3) if (mentioned_subs or mentioned_years) else chunks_per
            top_idx = np.argsort(-sims)[:top_k]
            for idx in top_idx:
                all_chunks.append((float(sims[idx]), key, source, year, texts[idx]))

    all_chunks.sort(key=lambda x: x[0], reverse=True)
    return all_chunks


# ------------------------------------------ PDF percentage calculation -----

def calculate_pdf_percentage(answer: str, retrieved: list,
                              question_type: str) -> tuple:
    """
    Calculate PDF% by checking how many specific numbers in the answer
    also appear in the retrieved PDF chunks.
    """
    answer_lower = answer.lower()

    not_found_phrases = [
        "not available in the uploaded",
        "not found in the",
        "not present in",
        "cannot find this in",
        "not mentioned in",
        "no information available",
        "does not appear in",
    ]
    if any(p in answer_lower for p in not_found_phrases):
        return 5, 95

    num_pattern = r'\b\d[\d,]*(?:\.\d+)?(?:\s*(?:crore|lakh|tonne|mt|%|rs|rupee))?\b'
    answer_nums = set(re.findall(num_pattern, answer_lower))
    chunk_text  = " ".join(t for _, _, _, _, t in retrieved)
    chunk_nums  = set(re.findall(num_pattern, chunk_text.lower()))

    if answer_nums and chunk_nums:
        overlap = len(answer_nums & chunk_nums)
        ratio   = overlap / len(answer_nums)
    else:
        ratio = 0.5

    if question_type == "factual":
        pdf_pct = int(70 + (ratio * 25))
        pdf_pct = max(70, min(95, pdf_pct))
    elif question_type == "comparison":
        pdf_pct = int(75 + (ratio * 20))
        pdf_pct = max(75, min(95, pdf_pct))
    else:
        pdf_pct = int(35 + (ratio * 35))
        pdf_pct = max(35, min(70, pdf_pct))

    return pdf_pct, 100 - pdf_pct


# ------------------------------------------------ hallucination correction --

WRONG_EXPANSIONS = {
    "sterlite copper limited":               "South Eastern Coalfields Limited",
    "steel authority of india limited":      "South Eastern Coalfields Limited",
    "state electricity corporation limited": "South Eastern Coalfields Limited",
    "south eastern coal limited":            "South Eastern Coalfields Limited",
    "south-eastern coalfields":              "South Eastern Coalfields Limited",
    "southeastern coalfields limited":       "South Eastern Coalfields Limited",
    "mahanagar coalfields limited":          "Mahanadi Coalfields Limited",
    "mahanagar coal limited":                "Mahanadi Coalfields Limited",
    "maharashtra coalfields limited":        "Mahanadi Coalfields Limited",
    "mahanadi coal limited":                 "Mahanadi Coalfields Limited",
    "eastern coal limited":                  "Eastern Coalfields Limited",
    "electrochemical limited":               "Eastern Coalfields Limited",
    "national chemical laboratory":          "Northern Coalfields Limited",
    "national coalfields limited":           "Northern Coalfields Limited",
    "western coal limited":                  "Western Coalfields Limited",
    "west coalfields limited":               "Western Coalfields Limited",
    "central coal limited":                  "Central Coalfields Limited",
    "bharat coal coke limited":              "Bharat Coking Coal Limited",
}

CODE_CORRECT_NAME = {
    "MCL":    "Mahanadi Coalfields Limited",
    "SECL":   "South Eastern Coalfields Limited",
    "ECL":    "Eastern Coalfields Limited",
    "NCL":    "Northern Coalfields Limited",
    "WCL":    "Western Coalfields Limited",
    "CCL":    "Central Coalfields Limited",
    "BCCL":   "Bharat Coking Coal Limited",
    "CMPDIL": "Central Mine Planning & Design Institute Limited",
}


def correct_hallucinations(text: str) -> str:
    corrected = text
    for wrong, correct in WRONG_EXPANSIONS.items():
        corrected = re.compile(re.escape(wrong), re.IGNORECASE).sub(correct, corrected)
    for code, correct_name in CODE_CORRECT_NAME.items():
        corrected = re.sub(
            rf'\b{code}\s*\(([^)]+)\)',
            lambda m, cn=correct_name: (
                f"{code} ({cn})"
                if cn.lower() not in m.group(1).lower()
                else m.group(0)
            ),
            corrected, flags=re.IGNORECASE,
        )
    return corrected


# -------------------------------------------------------------- prompting ---

def build_definitions_block(mentioned_codes=None):
    lines = [
        "MANDATORY DEFINITIONS — use ONLY these exact names.\n",
        "All are companies under Coal India Limited (CIL):\n",
    ]
    for code, name in config.SUBSIDIARIES.items():
        lines.append(f"  {code} = {name}")
    lines.append(
        "\n\nCRITICAL CORRECTIONS:\n"
        "  SECL = South Eastern Coalfields Limited (coal mining, Bilaspur)\n"
        "  MCL  = Mahanadi Coalfields Limited (coal mining, Sambalpur)\n"
        "  NCL  = Northern Coalfields Limited (coal mining, Singrauli)\n"
        "  ECL  = Eastern Coalfields Limited (coal mining, Sanctoria)\n"
    )
    if mentioned_codes:
        lines.append("\nQuestion specifically asks about:\n")
        for code in mentioned_codes:
            lines.append(f"  {code} = {config.SUBSIDIARIES.get(code, code)}")
    return "\n".join(lines)


def build_prompt(question: str, retrieved: list,
                 mentioned_subs: list, question_type: str):
    """Build prompt based on question type."""

    # Group chunks by file key
    by_key = {}
    for score, key, source, year, text in retrieved:
        by_key.setdefault(key, []).append((score, source, year, text))

    # Build context sections — each labeled with source and year
    context_sections = []
    for key in by_key:
        parts   = key.split("_")
        source  = parts[0] if len(parts) == 2 else key
        year    = parts[1] if len(parts) == 2 else ""
        name    = config.SUBSIDIARIES.get(source, source)
        header  = f"=== {source} — {name} | FY {year} ==="
        chunks  = "\n\n".join(t for _, _, _, t in by_key[key])
        context_sections.append(f"{header}\n{chunks}")

    context_block = "\n\n" + "\n\n".join(context_sections)
    definitions   = build_definitions_block(mentioned_codes=mentioned_subs)

    # Focus instruction
    focus = ""
    if mentioned_subs:
        focus += (
            f"\nFOCUS: Question is about {' and '.join(mentioned_subs)}. "
            f"Answer ONLY from their own data sections in the context.\n"
        )
    mentioned_years = detect_mentioned_years(question)
    if mentioned_years:
        focus += (
            f"\nYEAR FOCUS: Question mentions FY {', '.join(mentioned_years)}. "
            f"Use ONLY data from those year sections.\n"
        )

    if question_type in ("factual", "comparison"):
        system_prompt = (
            f"{definitions}\n\n"
            "You are IntelliMine, a strict data analyst for Coal India Limited.\n\n"

            "STRICT PDF-ONLY RULE:\n"
            "Answer EXCLUSIVELY from the CONTEXT below from uploaded annual report PDFs.\n"
            "You are FORBIDDEN from using any training data or external knowledge.\n"
            "If the exact answer is NOT in the CONTEXT, say:\n"
            "'This specific information is not available in the uploaded PDF data.'\n"
            "Then and ONLY then may you add a brief general note clearly marked as "
            "general knowledge.\n\n"

            "ACCURACY:\n"
            "1. Quote EXACT figures — Rs. crore, MT, %. Do not round or approximate.\n"
            "2. Always state which report and year the figure comes from.\n"
            "3. Never invent numbers, names, or facts.\n"
            "4. For year comparisons, extract figures for each year separately.\n\n"

            "WRITING:\n"
            "- Professional human analyst tone.\n"
            "- No *, **, #, ##, or bullet dashes.\n"
            "- Use 1. 2. 3. for lists.\n"
            "- Never start with Certainly or Of course.\n"
            "- Complete your answer fully."
        )
        user_prompt = (
            f"CONTEXT (from uploaded PDFs only):\n{context_block}\n\n"
            f"DEFINITIONS:\n{definitions}\n"
            f"{focus}\n"
            f"QUESTION: {question}\n\n"
            f"ANSWER (exact PDF figures only, state year/company source, no markdown):"
        )

    else:
        # Suggestion — hybrid
        system_prompt = (
            f"{definitions}\n\n"
            "You are IntelliMine, a senior analyst for Coal India Limited.\n\n"

            "HYBRID ANSWER RULE:\n"
            "1. Start by using CONTEXT data — real figures and facts from the PDFs.\n"
            "2. Then extend with expert knowledge of coal mining industry and strategy.\n"
            "3. Clearly state when you move from PDF data to expert opinion.\n\n"

            "ACCURACY:\n"
            "1. Use exact PDF figures as the foundation.\n"
            "2. State which report and year each figure comes from.\n"
            "3. Label suggestions as expert recommendations.\n\n"

            "WRITING:\n"
            "- Professional human analyst tone.\n"
            "- No *, **, #, ##, or bullet dashes.\n"
            "- Use 1. 2. 3. for suggestions.\n"
            "- Never start with Certainly or Of course.\n"
            "- Complete your answer fully."
        )
        user_prompt = (
            f"CONTEXT (from uploaded PDFs — use as foundation):\n{context_block}\n\n"
            f"DEFINITIONS:\n{definitions}\n"
            f"{focus}\n"
            f"QUESTION: {question}\n\n"
            f"ANSWER (ground in PDF data first, then expert advice, no markdown):"
        )

    return system_prompt, user_prompt


# -------------------------------------------------------- ollama calls ------

def ask_ollama_chat(system_prompt, user_prompt, history=None):
    url      = f"{config.OLLAMA_HOST}/api/chat"
    messages = [{"role": "system", "content": system_prompt}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_prompt})
    payload = {
        "model":      config.CHAT_MODEL,
        "messages":   messages,
        "stream":     False,
        "keep_alive": config.KEEP_ALIVE,
        "options":    {
            "num_predict":    config.MAX_RESPONSE_TOKENS,
            "temperature":    0.05,
            "top_p":          0.85,
            "repeat_penalty": 1.1,
        },
    }
    resp = requests.post(url, json=payload, timeout=300)
    resp.raise_for_status()
    return correct_hallucinations(resp.json()["message"]["content"])


def stream_ollama_chat(system_prompt, user_prompt, history=None):
    url      = f"{config.OLLAMA_HOST}/api/chat"
    messages = [{"role": "system", "content": system_prompt}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_prompt})
    payload = {
        "model":      config.CHAT_MODEL,
        "messages":   messages,
        "stream":     True,
        "keep_alive": config.KEEP_ALIVE,
        "options":    {
            "num_predict":    config.MAX_RESPONSE_TOKENS,
            "temperature":    0.05,
            "top_p":          0.85,
            "repeat_penalty": 1.1,
        },
    }
    buffer = ""
    with requests.post(url, json=payload, timeout=300, stream=True) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line:
                continue
            chunk   = json.loads(line)
            content = chunk.get("message", {}).get("content", "")
            if content:
                buffer += content
                if any(buffer.endswith(c) for c in [" ", "\n", ".", ",", "!", "?"]):
                    yield correct_hallucinations(buffer)
                    buffer = ""
            if chunk.get("done"):
                if buffer:
                    yield correct_hallucinations(buffer)
                break


# --------------------------------------------------------- high-level API ---

def retrieve_and_build(question: str, year_filter: str = "all"):
    """Main entry point for Flask streaming endpoint."""
    question_type  = classify_question(question)
    mentioned_subs = detect_mentioned_subsidiaries(question)
    retrieved      = retrieve_chunks(question, year_filter=year_filter)

    system_prompt, user_prompt = build_prompt(
        question, retrieved, mentioned_subs, question_type
    )

    # Build sources list — only relevant files
    seen_keys   = []
    raw_sources = []
    for score, key, source, year, text in retrieved:
        if key not in seen_keys:
            seen_keys.append(key)
            name = config.SUBSIDIARIES.get(source, source)
            raw_sources.append({
                "code":    key,
                "label":  f"{source} FY {year}",
                "company": name,
                "year":    year,
                "source":  source,
                "score":   round(score, 4),
                "snippet": text[:200] + "...",
            })

    # Filter to only relevant sources
    if mentioned_subs:
        sources = [s for s in raw_sources if s["source"] in mentioned_subs]
        if not sources:
            sources = raw_sources[:3]
    else:
        sources = raw_sources[:4]

    return system_prompt, user_prompt, sources, question_type, retrieved