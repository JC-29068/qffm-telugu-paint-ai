import asyncio
import concurrent.futures
import os
import sys
import tempfile

import edge_tts
import numpy as np
import sounddevice as sd
import speech_recognition as sr
from playsound3 import playsound

from conversation import ConversationManager, State
from config import PHRASE_TIME_LIMIT, STT_LANGUAGE, TTS_VOICE


def speak_text(text: str) -> None:
    if not text:
        return

    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
        filename = tmp.name

    async def generate_audio() -> None:
        communicate = edge_tts.Communicate(text, TTS_VOICE)
        await communicate.save(filename)

    try:
        asyncio.run(generate_audio())
        playsound(filename)
    except Exception as exc:
        print(f"TTS error: {exc}", file=sys.stderr)
    finally:
        try:
            os.remove(filename)
        except OSError:
            pass


def listen_to_user() -> str | None:
    recognizer = sr.Recognizer()
    recognizer.energy_threshold = 180
    recognizer.dynamic_energy_threshold = True
    recognizer.dynamic_energy_adjustment_damping = 0.12
    recognizer.dynamic_energy_ratio = 1.4
    recognizer.pause_threshold = 1.0
    sample_rate = 16000
    channels = 1
    try:
        print("వినడానికి ప్రయత్నిస్తున్నాను...")
        audio_data = sd.rec(
            int(PHRASE_TIME_LIMIT * sample_rate),
            samplerate=sample_rate,
            channels=channels,
            dtype='int16',
        )
        sd.wait()
        peak = int(np.max(np.abs(audio_data))) if audio_data.size else 0
        if 0 < peak < 26000:
            gain = min(26000 / peak, 4.0)
            audio_data = np.clip(audio_data.astype(np.float32) * gain, -32768, 32767).astype(np.int16)
        audio_bytes = audio_data.tobytes()
        audio = sr.AudioData(audio_bytes, sample_rate, 2)

        # Try all languages concurrently with a bounded timeout instead of
        # one request at a time, so a slow network can't stack up multiple
        # sequential request delays (this caused ~30s reply lag).
        languages = (STT_LANGUAGE, "en-IN", "en-US", "hi-IN")
        timeout = 6.0
        results: dict[str, str] = {}

        def attempt(lang: str) -> None:
            try:
                result = recognizer.recognize_google(audio, language=lang, operation_timeout=timeout)
                if result:
                    results[lang] = result.strip()
            except sr.UnknownValueError:
                pass
            except sr.RequestError:
                pass

        with concurrent.futures.ThreadPoolExecutor(max_workers=len(languages)) as pool:
            futures = [pool.submit(attempt, lang) for lang in languages]
            concurrent.futures.wait(futures, timeout=timeout + 1)

        text = None
        for lang in languages:
            if lang in results:
                text = results[lang]
                break

        if not text:
            raise sr.UnknownValueError()
        print(f"మీరు పలికింది: {text}")
        return text.strip()
    except sr.UnknownValueError:
        print("మాటలు అర్థం కాలేదు.")
        return None
    except sr.RequestError as exc:
        print(f"Speech recognition service లో లోపం: {exc}")
        return None
    except Exception as exc:
        print(f"శ్రవణ విఫలం: {exc}")
        return None


def get_user_input(prompt_text: str) -> str:
    spoken = listen_to_user()
    if spoken:
        return spoken

    print("క్షమించండి, మైక్రోఫోన్ వినికిడి లేకపోవచ్చు. దయచేసి టైప్ చేయండి:")
    return input("> ").strip()


def main() -> None:
    manager = ConversationManager()
    opening = manager.get_opening_message()
    speak_text(opening)
    manager.state = State.ASK_NAME

    while True:
        user_input = get_user_input("")
        response, should_continue = manager.process(user_input)
        speak_text(response)
        if not should_continue:
            break

    print("వాయిస్ అసిస్టెంట్ సెషన్ ముగిసింది.")


if __name__ == "__main__":
    main()
