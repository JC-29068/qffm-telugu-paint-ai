"""Server-side speech-to-text helpers."""

from __future__ import annotations

import concurrent.futures
import io
import wave

try:
    import speech_recognition as sr
except ImportError:
    sr = None  # type: ignore

STT_LANGUAGES = ("en-IN", "en-US", "te-IN", "hi-IN")


def _amplify_wav(wav_bytes: bytes, target_peak: int = 26000) -> bytes:
    """Normalize quiet 16-bit PCM WAV audio before sending it to STT."""
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as src:
            params = src.getparams()
            frames = src.readframes(src.getnframes())
    except Exception:
        return wav_bytes

    if params.sampwidth != 2 or not frames:
        return wav_bytes

    samples = bytearray(frames)
    peak = 0
    for index in range(0, len(samples), 2):
        value = int.from_bytes(samples[index:index + 2], "little", signed=True)
        peak = max(peak, abs(value))

    if peak <= 0 or peak >= target_peak:
        return wav_bytes

    gain = min(target_peak / peak, 4.0)
    for index in range(0, len(samples), 2):
        value = int.from_bytes(samples[index:index + 2], "little", signed=True)
        value = max(-32768, min(32767, int(value * gain)))
        samples[index:index + 2] = value.to_bytes(2, "little", signed=True)

    out = io.BytesIO()
    with wave.open(out, "wb") as dst:
        dst.setparams(params)
        dst.writeframes(bytes(samples))
    return out.getvalue()


def transcribe_audio(wav_bytes: bytes) -> tuple[str, str | None, str | None]:
    """Return (text, language, error)."""
    if not sr:
        return "", None, "SpeechRecognition not installed"

    if not wav_bytes:
        return "", None, "Empty audio"

    recognizer = sr.Recognizer()
    recognizer.energy_threshold = 180
    recognizer.dynamic_energy_threshold = True
    recognizer.dynamic_energy_adjustment_damping = 0.12
    recognizer.dynamic_energy_ratio = 1.4
    recognizer.pause_threshold = 1.0
    recognizer.non_speaking_duration = 0.6

    try:
        normalized = _amplify_wav(wav_bytes)
        with sr.AudioFile(io.BytesIO(normalized)) as source:
            audio = recognizer.record(source)
    except Exception as exc:
        return "", None, f"Invalid audio: {exc}"

    # Try all languages concurrently with a bounded timeout instead of one
    # request at a time — sequential 4-language lookups with no timeout is
    # what causes ~30s reply delays when the network is slow.
    timeout = 6.0
    results: dict[str, str] = {}
    errors: list[str] = []

    def attempt(lang: str) -> None:
        try:
            text = recognizer.recognize_google(audio, language=lang, operation_timeout=timeout)
            cleaned = (text or "").strip()
            if cleaned:
                results[lang] = cleaned
        except sr.UnknownValueError:
            pass
        except sr.RequestError as exc:
            errors.append(str(exc))
        except Exception as exc:
            errors.append(str(exc))

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(STT_LANGUAGES)) as pool:
        futures = {pool.submit(attempt, lang): lang for lang in STT_LANGUAGES}
        try:
            for future in concurrent.futures.as_completed(futures, timeout=timeout + 1):
                future.result()
        except concurrent.futures.TimeoutError:
            pass

    # Prefer the result matching the first language in priority order.
    for lang in STT_LANGUAGES:
        if lang in results:
            return results[lang], lang, None

    if errors:
        return "", None, errors[0]
    return "", None, "Could not understand speech"
