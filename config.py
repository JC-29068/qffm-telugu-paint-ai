"""Configuration for Telugu Voice AI Agent."""

import os

# Telugu TTS voice (female: ShrutiNeural, male: MohanNeural)
TTS_VOICE = os.getenv("TTS_VOICE", "te-IN-ShrutiNeural")

# Speech recognition language
STT_LANGUAGE = "te-IN"

# Optional: OpenAI for smarter replies (set OPENAI_API_KEY env var)
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# Listen timeout (seconds)
LISTEN_TIMEOUT = 8
PHRASE_TIME_LIMIT = 12
