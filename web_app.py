"""Web UI for Telugu Voice AI Agent."""

from __future__ import annotations

import asyncio
import io
import uuid
from typing import Any

import edge_tts
from flask import Flask, jsonify, render_template, request, session

from config import TTS_VOICE
from conversation import ConversationManager, State
from stt import transcribe_audio

app = Flask(__name__)
app.secret_key = "telugu-voice-agent-secret-change-in-prod"

# In-memory sessions: session_id -> ConversationManager
_sessions: dict[str, ConversationManager] = {}


def _get_session_id() -> str:
    sid = session.get("sid")
    if not sid or sid not in _sessions:
        sid = str(uuid.uuid4())
        session["sid"] = sid
        _sessions[sid] = ConversationManager()
    return sid


def _manager(sid: str) -> ConversationManager:
    if sid not in _sessions:
        _sessions[sid] = ConversationManager()
    return _sessions[sid]


async def _generate_tts(text: str) -> bytes:
    communicate = edge_tts.Communicate(text, TTS_VOICE)
    buf = io.BytesIO()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    return buf.getvalue()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/start", methods=["POST"])
def api_start():
    sid = str(uuid.uuid4())
    session["sid"] = sid
    conv = ConversationManager()
    conv.state = State.ASK_NAME
    opening = conv.get_opening_message()
    conv.history.append({"role": "assistant", "content": opening})
    _sessions[sid] = conv

    return jsonify(
        {
            "session_id": sid,
            "message": opening,
            "continue": True,
            "user_name": None,
        }
    )


@app.route("/api/chat", methods=["POST"])
def api_chat():
    data: dict[str, Any] = request.get_json(silent=True) or {}
    sid = data.get("session_id") or _get_session_id()
    text = (data.get("message") or "").strip()

    conv = _manager(sid)
    response, should_continue = conv.process(text)

    return jsonify(
        {
            "session_id": sid,
            "message": response,
            "continue": should_continue,
            "user_name": conv.user_name,
        }
    )


@app.route("/api/stt", methods=["POST"])
def api_stt():
    audio = request.files.get("audio")
    if not audio:
        return jsonify({"text": "", "error": "No audio uploaded"}), 400

    wav_bytes = audio.read()
    text, language, error = transcribe_audio(wav_bytes)

    if text:
        return jsonify({"text": text, "language": language, "error": None})

    return jsonify({"text": "", "language": None, "error": error or "Could not understand"})


@app.route("/api/tts", methods=["POST"])
def api_tts():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "No text"}), 400

    try:
        audio = asyncio.run(_generate_tts(text))
        return app.response_class(audio, mimetype="audio/mpeg")
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/reset", methods=["POST"])
def api_reset():
    data = request.get_json(silent=True) or {}
    sid = data.get("session_id")
    if sid and sid in _sessions:
        del _sessions[sid]
    return api_start()


def main() -> None:
    print("Telugu Voice AI Web App")
    print("Open in browser: http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    main()
