"""Speech-to-text and text-to-speech for Telugu Voice AI Agent."""

from __future__ import annotations

import asyncio
import io
import os
import tempfile
import wave

import edge_tts
import numpy as np

from config import LISTEN_TIMEOUT, PHRASE_TIME_LIMIT, STT_LANGUAGE, TTS_VOICE

try:
    import sounddevice as sd
except ImportError:
    sd = None  # type: ignore

try:
    import speech_recognition as sr
except ImportError:
    sr = None  # type: ignore

try:
    from playsound3 import playsound
except ImportError:
    playsound = None  # type: ignore

SAMPLE_RATE = 16000
TARGET_PEAK = 26000


class VoiceEngine:
    def __init__(self, text_mode: bool = False):
        self.text_mode = text_mode
        self._recognizer = sr.Recognizer() if sr else None
        self._has_mic = sd is not None and sr is not None
        if not text_mode and not self._has_mic:
            print("Microphone libraries not available — using text mode.")
            self.text_mode = True

    def speak(self, text: str) -> None:
        if not text:
            return
        print(f"\nAI: {text}\n", flush=True)
        if self.text_mode:
            return

        async def _generate():
            communicate = edge_tts.Communicate(text, TTS_VOICE)
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3")
            tmp_path = tmp.name
            tmp.close()
            try:
                await communicate.save(tmp_path)
                self._play_audio(tmp_path)
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

        asyncio.run(_generate())

    def _play_audio(self, path: str) -> None:
        if playsound:
            playsound(path)
            return
        os.system(f'start /wait "" "{path}"')

    def listen(self) -> str:
        if self.text_mode:
            return input("You: ").strip()

        if not self._recognizer or not sd:
            return input("You: ").strip()

        print("Listening...", flush=True)
        audio_data = self._record_audio()
        if audio_data is None:
            return ""

        audio = self._to_sr_audio(audio_data)
        text = self._recognize_fast(audio, (STT_LANGUAGE, "en-IN", "en-US"))
        if text:
            print(f"You: {text}")
        return text

    def _recognize_fast(self, audio, languages: tuple[str, ...], timeout: float = 6.0) -> str:
        """Try all languages concurrently instead of one-by-one, bounded by a
        hard timeout, so a slow/unavailable network can't stack up 3x the
        per-request latency (this was the cause of ~30s reply delays).
        """
        import concurrent.futures

        def attempt(lang: str) -> str:
            try:
                result = self._recognizer.recognize_google(
                    audio, language=lang, operation_timeout=timeout
                )
                return (result or "").strip()
            except (sr.UnknownValueError, sr.RequestError):
                return ""
            except Exception:
                return ""

        with concurrent.futures.ThreadPoolExecutor(max_workers=len(languages)) as pool:
            futures = {pool.submit(attempt, lang): lang for lang in languages}
            try:
                for future in concurrent.futures.as_completed(futures, timeout=timeout + 1):
                    result = future.result()
                    if result:
                        return result
            except concurrent.futures.TimeoutError:
                pass
        return ""

    def _record_audio(self) -> np.ndarray | None:
        """Record from mic until silence or timeout.

        Deterministic 3-phase state machine (no dead branches):
          1. CALIBRATING - measure ambient noise floor for a fixed window.
          2. WAITING     - waiting for speech to start; bail out on LISTEN_TIMEOUT.
          3. SPEAKING    - capturing; stop after a run of silence or PHRASE_TIME_LIMIT.

        Uses RMS energy (not mean-abs), which is a more reliable loudness
        measure across different voice pitches than raw mean-of-abs, and the
        threshold is clamped between fixed bounds so ambient noise can never
        push it out of reach of a normal speaking voice.
        """
        block = int(SAMPLE_RATE * 0.1)  # 100ms blocks
        calibration_blocks = 5  # 0.5s ambient noise sample
        max_speech_blocks = int(SAMPLE_RATE * PHRASE_TIME_LIMIT / block)
        max_wait_blocks = int(SAMPLE_RATE * LISTEN_TIMEOUT / block)
        silence_blocks_to_stop = int(SAMPLE_RATE * 1.5 / block)

        MIN_THRESHOLD = 80   # floor: never require louder than this to trigger
        MAX_THRESHOLD = 500  # ceiling: never get so high a normal voice can't clear it

        def rms_energy(chunk: np.ndarray) -> float:
            return float(np.sqrt(np.mean(np.square(chunk.astype(np.float32)))))

        threshold = MIN_THRESHOLD
        frames: list[np.ndarray] = []
        noise_levels: list[float] = []
        phase = "CALIBRATING"
        silent_run = 0
        blocks_waited = 0
        speech_blocks_captured = 0

        try:
            with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16") as stream:
                while True:
                    data, _ = stream.read(block)
                    chunk = data[:, 0]
                    energy = rms_energy(chunk)

                    if phase == "CALIBRATING":
                        noise_levels.append(energy)
                        if len(noise_levels) >= calibration_blocks:
                            baseline = sorted(noise_levels)[len(noise_levels) // 2]
                            threshold = max(MIN_THRESHOLD, min(MAX_THRESHOLD, baseline * 2.2))
                            phase = "WAITING"
                        continue

                    if phase == "WAITING":
                        if energy > threshold:
                            phase = "SPEAKING"
                            silent_run = 0
                            frames.append(chunk)
                            speech_blocks_captured += 1
                        else:
                            blocks_waited += 1
                            if blocks_waited >= max_wait_blocks:
                                return None  # genuine timeout, no speech detected
                        continue

                    # phase == "SPEAKING"
                    frames.append(chunk)
                    speech_blocks_captured += 1
                    if energy > threshold:
                        silent_run = 0
                    else:
                        silent_run += 1
                        if silent_run >= silence_blocks_to_stop:
                            break
                    if speech_blocks_captured >= max_speech_blocks:
                        break
        except Exception as exc:
            print(f"Recording error: {exc}")
            return None

        if not frames:
            return None
        recording = np.concatenate(frames)
        peak = int(np.max(np.abs(recording))) if recording.size else 0
        if 0 < peak < TARGET_PEAK:
            gain = min(TARGET_PEAK / peak, 4.0)
            recording = np.clip(recording.astype(np.float32) * gain, -32768, 32767).astype(np.int16)
        return recording

    def _to_sr_audio(self, recording: np.ndarray):
        wav_io = io.BytesIO()
        with wave.open(wav_io, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SAMPLE_RATE)
            wf.writeframes(recording.tobytes())
        wav_io.seek(0)
        with sr.AudioFile(wav_io) as source:
            return self._recognizer.record(source)

    def warmup(self) -> None:
        pass
