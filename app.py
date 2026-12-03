"""
app.py
------
Flask server for IntelliMine — Coal India AI Analyst.
PDF% is calculated server-side after streaming completes.
"""

import os
import json
from datetime import datetime
from flask import (
    Flask, request, jsonify,
    render_template, session,
    Response, stream_with_context,
)

import config
import rag

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "cil-intellimine-secret")


# --------------------------------------------------------- history helpers --

def load_history():
    if not os.path.exists(config.HISTORY_FILE):
        return []
    with open(config.HISTORY_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_history(history):
    os.makedirs(os.path.dirname(config.HISTORY_FILE), exist_ok=True)
    with open(config.HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2, ensure_ascii=False)


# ------------------------------------------------------------------ routes --

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/years")
def api_years():
    """Return list of ingested CIL years for the sidebar."""
    return jsonify(config.get_ingested_years())


@app.route("/api/history", methods=["GET"])
def api_history():
    return jsonify(load_history())


@app.route("/api/history/clear", methods=["POST"])
def api_clear_history():
    save_history([])
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/chat_stream", methods=["POST"])
def api_chat_stream():
    data        = request.get_json(force=True)
    question    = (data.get("question") or "").strip()
    year_filter = (data.get("year_filter") or "all").strip()

    if not question:
        return jsonify({"error": "Question cannot be empty."}), 400

    all_keys = rag.get_all_processed_keys()
    if not all_keys:
        return jsonify({
            "error": "No data ingested yet. Run: python ingest.py"
        }), 400

    conv_history = session.get("conv_history", [])

    try:
        system_prompt, user_prompt, sources, question_type, retrieved = \
            rag.retrieve_and_build(question, year_filter=year_filter)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    # Accumulate the full answer to calculate PDF% after streaming
    full_answer_store = []

    def generate():
        try:
            for piece in rag.stream_ollama_chat(
                system_prompt, user_prompt, history=conv_history
            ):
                full_answer_store.append(piece)
                yield piece
        except Exception as e:
            yield f"\n\n[Error: {e}]"
            return

        answer_text = "".join(full_answer_store)

        # Calculate PDF% server-side
        pdf_pct, model_pct = rag.calculate_pdf_percentage(
            answer_text, retrieved, question_type
        )

        # Update session
        conv_history.append({"role": "user",      "content": question})
        conv_history.append({"role": "assistant", "content": answer_text})
        session["conv_history"] = conv_history[-20:]

        # Save to history
        history = load_history()
        history.append({
            "timestamp":     datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "question":      question,
            "answer":        answer_text,
            "question_type": question_type,
            "pdf_pct":       pdf_pct,
            "model_pct":     model_pct,
            "sources":       [{"code": s["code"], "label": s["label"]} for s in sources],
        })
        save_history(history)

        # Send PDF% as a final special token the frontend reads
        yield f"\n\n__PDF_PCT__{pdf_pct}__{model_pct}__END_PCT__"

    return Response(
        stream_with_context(generate()),
        mimetype="text/plain",
        headers={
            "X-Sources":       json.dumps(sources),
            "X-Question-Type": question_type,
        },
    )


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000, use_reloader=False)
