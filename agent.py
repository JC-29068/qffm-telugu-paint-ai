"""Telugu Voice AI Agent - main entry point."""

from __future__ import annotations

import argparse
import sys
import time

# Windows console UTF-8 for Telugu
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from conversation import ConversationManager, State
from speech import VoiceEngine


def run(text_mode: bool = False) -> None:
    voice = VoiceEngine(text_mode=text_mode)
    conv = ConversationManager()

    print("=" * 50, flush=True)
    print("  Telugu Voice AI Agent", flush=True)
    print("  Ctrl+C to exit", flush=True)
    if text_mode:
        print("  Mode: TEXT (type your responses)", flush=True)
    else:
        print("  Mode: VOICE (speak into microphone)", flush=True)
    print("=" * 50, flush=True)

    voice.warmup()
    time.sleep(0.3)

    # Opening greeting
    opening = conv.get_opening_message()
    conv.state = State.ASK_NAME
    conv.history.append({"role": "assistant", "content": opening})
    voice.speak(opening)

    running = True
    while running:
        user_text = voice.listen()

        if not user_text:
            unclear = "క్షమించండి, నేను సరిగ్గా వినలేకపోయాను. మరోసారి చెప్పగలరా?"
            voice.speak(unclear)
            continue

        response, running = conv.process(user_text)
        voice.speak(response)
        time.sleep(0.2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Telugu Voice AI Agent")
    parser.add_argument(
        "--text",
        action="store_true",
        help="Text mode (no microphone/TTS playback)",
    )
    args = parser.parse_args()

    try:
        run(text_mode=args.text)
    except KeyboardInterrupt:
        print("\n\nసెషన్ ముగిసింది. ధన్యవాదాలు!")
        sys.exit(0)


if __name__ == "__main__":
    main()
