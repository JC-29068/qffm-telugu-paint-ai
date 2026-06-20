# Telugu Voice AI Agent

A natural Telugu-speaking voice assistant for real-time conversations.

## Features

- Telugu text-to-speech (Microsoft Edge neural voice)
- Speech recognition (Telugu + English fallback)
- Human-like conversation flow (greeting → name → help)
- Optional OpenAI for smarter replies (`OPENAI_API_KEY`)

## Setup

```bash
cd telugu-voice-agent
pip install -r requirements.txt
```

**Windows note:** Run with UTF-8 for Telugu text display:

```powershell
$env:PYTHONIOENCODING='utf-8'
python agent.py
```

## Run (Web UI — recommended)

Double-click **`run_web.bat`** or:

```powershell
cd "C:\Users\JAY CHANDRA\telugu-voice-agent"
pip install -r requirements.txt
python web_app.py
```

Then open **http://127.0.0.1:5000** in Chrome.

- Click the **mic button** to speak
- Uses browser speech recognition (Telugu)
- AI replies with natural Telugu voice

## Run (Terminal voice mode)

```bash
python agent.py
```

**Text mode (for testing without mic):**

```bash
python agent.py --text
```

## Optional: Smarter replies

```bash
set OPENAI_API_KEY=your-key-here
python agent.py
```

## Conversation flow

1. Agent greets in Telugu and asks your name
2. Remembers your name and offers help
3. Continues natural conversation
4. Say "bye" or "సెలవు" to end
