const chatArea = document.getElementById("chatArea");
const micBtn = document.getElementById("micBtn");
const micLabel = document.getElementById("micLabel");
const resetBtn = document.getElementById("resetBtn");
const stopBtn = document.getElementById("stopBtn");
const statusDot = document.getElementById("statusDot");
const statusText = document.getElementById("statusText");
const liveTranscript = document.getElementById("liveTranscript");
const textInput = document.getElementById("textInput");
const sendBtn = document.getElementById("sendBtn");

let sessionId = null;
let isRecording = false;
let isSpeaking = false;
let isProcessing = false;
let canContinue = true;
let currentAudio = null;
let mediaStream = null;
let mediaRecorder = null;
let audioChunks = [];
let recordTimer = null;
let recognition = null;
let browserTranscript = "";

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const MAX_RECORD_SEC = 12;
const AUDIO_GAIN = 1.8;

function setStatus(text, mode = "idle") {
  statusText.textContent = text;
  statusDot.className = "status-dot";
  if (mode === "listening") statusDot.classList.add("listening");
  if (mode === "speaking") statusDot.classList.add("speaking");
}

function setLiveText(text) {
  liveTranscript.textContent = text || "";
  liveTranscript.classList.toggle("visible", Boolean(text));
}

function addBubble(text, role) {
  const welcome = chatArea.querySelector(".welcome-card");
  if (welcome) welcome.remove();

  const bubble = document.createElement("div");
  bubble.className = `bubble ${role}`;
  bubble.textContent = text;
  chatArea.appendChild(bubble);
  chatArea.scrollTop = chatArea.scrollHeight;
}

function updateMicState() {
  const busy = isSpeaking || isProcessing;
  micBtn.disabled = busy || !canContinue;
  textInput.disabled = busy || !canContinue;
  sendBtn.disabled = busy || !canContinue;
}

async function playTTS(text) {
  stopAudio();
  isSpeaking = true;
  updateMicState();
  setStatus("మాట్లాడుతున్నాను...", "speaking");

  try {
    const res = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });

    if (!res.ok) throw new Error("TTS failed");

    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    currentAudio = new Audio(url);

    await new Promise((resolve, reject) => {
      currentAudio.onended = () => {
        URL.revokeObjectURL(url);
        resolve();
      };
      currentAudio.onerror = reject;
      currentAudio.play().catch(reject);
    });
  } catch (err) {
    console.error("TTS error:", err);
  } finally {
    isSpeaking = false;
    updateMicState();
    setStatus(canContinue ? "మీ turn — మాట్లాడండి" : "సంభాషణ ముగిసింది");

    if (canContinue) {
      setTimeout(() => startRecording(), 700);
    }
  }
}

function stopAudio() {
  if (currentAudio) {
    currentAudio.pause();
    currentAudio = null;
  }
  isSpeaking = false;
}

async function sendMessage(text) {
  const cleaned = (text || "").trim();
  if (!cleaned || isProcessing) return;

  isProcessing = true;
  updateMicState();
  setLiveText("");
  addBubble(cleaned, "user");
  setStatus("ఆలోచిస్తున్నాను...");

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, message: cleaned }),
    });

    const data = await res.json();
    sessionId = data.session_id;
    canContinue = data.continue;

    addBubble(data.message, "ai");
    await playTTS(data.message);

    if (!canContinue) {
      micLabel.textContent = "ముగిసింది";
    }
  } catch (err) {
    console.error(err);
    setStatus("సమస్య వచ్చింది — మళ్లీ ప్రయత్నించండి");
  } finally {
    isProcessing = false;
    updateMicState();
  }
}

function encodeWAV(samples, sampleRate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);

  const writeString = (offset, str) => {
    for (let i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i));
  };

  writeString(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  writeString(8, "WAVE");
  writeString(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeString(36, "data");
  view.setUint32(40, samples.length * 2, true);

  let offset = 44;
  for (let i = 0; i < samples.length; i++, offset += 2) {
    view.setInt16(offset, samples[i], true);
  }

  return new Blob([buffer], { type: "audio/wav" });
}

function enhanceSamples(channel) {
  let peak = 0;
  for (let i = 0; i < channel.length; i++) {
    peak = Math.max(peak, Math.abs(channel[i]));
  }

  const normalizeGain = peak > 0 ? Math.min(0.92 / peak, 3.5) : 1;
  const gain = Math.max(AUDIO_GAIN, normalizeGain);
  const samples = new Int16Array(channel.length);

  for (let i = 0; i < channel.length; i++) {
    const boosted = channel[i] * gain;
    const limited = Math.tanh(boosted * 1.15) / Math.tanh(1.15);
    const s = Math.max(-1, Math.min(1, limited));
    samples[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }

  return samples;
}

async function blobToWav(blob) {
  const arrayBuffer = await blob.arrayBuffer();
  const audioCtx = new AudioContext({ sampleRate: 16000 });
  const decoded = await audioCtx.decodeAudioData(arrayBuffer);
  await audioCtx.close();

  const samples = enhanceSamples(decoded.getChannelData(0));
  return encodeWAV(samples, decoded.sampleRate);
}

async function transcribeOnServer(wavBlob) {
  const form = new FormData();
  form.append("audio", wavBlob, "speech.wav");

  const res = await fetch("/api/stt", { method: "POST", body: form });
  const data = await res.json();
  if (!res.ok || data.error) {
    console.warn("STT server:", data.error || res.statusText);
  }
  return data.text || "";
}

function setupBrowserRecognition() {
  if (!SpeechRecognition) return;

  recognition = new SpeechRecognition();
  recognition.lang = "te-IN";
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.maxAlternatives = 3;

  recognition.onresult = (event) => {
    let interim = "";
    let finalText = browserTranscript;

    for (let i = event.resultIndex; i < event.results.length; i++) {
      const result = event.results[i];
      const text = result[0].transcript.trim();
      if (result.isFinal) {
        finalText = `${finalText} ${text}`.trim();
      } else {
        interim = text;
      }
    }

    browserTranscript = finalText;
    setLiveText(finalText || interim || "వింటున్నాను...");
  };

  recognition.onerror = (event) => {
    if (event.error !== "no-speech" && event.error !== "aborted") {
      console.warn("Browser STT:", event.error);
    }
  };
}

async function ensureMicAccess() {
  if (mediaStream) return mediaStream;

  mediaStream = await navigator.mediaDevices.getUserMedia({
    audio: {
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
      channelCount: 1,
      sampleRate: 48000,
      sampleSize: 16,
    },
  });
  return mediaStream;
}

async function startRecording() {
  if (isRecording || isSpeaking || isProcessing || !canContinue) return;

  try {
    await ensureMicAccess();
  } catch (err) {
    setStatus("మైక్ permission ఇవ్వండి");
    micBtn.disabled = true;
    return;
  }

  browserTranscript = "";
  audioChunks = [];
  isRecording = true;
  micBtn.classList.add("listening");
  micLabel.textContent = "ఆపండి ⏹";
  setStatus("వింటున్నాను — మాట్లాడండి...", "listening");
  setLiveText("వింటున్నాను...");

  const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
    ? "audio/webm;codecs=opus"
    : "audio/webm";

  mediaRecorder = new MediaRecorder(mediaStream, { mimeType });
  mediaRecorder.ondataavailable = (e) => {
    if (e.data.size > 0) audioChunks.push(e.data);
  };
  mediaRecorder.onstop = () => processRecording();
  mediaRecorder.start(250);

  if (recognition) {
    try {
      recognition.start();
    } catch (_) {
      /* already started */
    }
  }

  recordTimer = setTimeout(() => {
    if (isRecording) stopRecording();
  }, MAX_RECORD_SEC * 1000);
}

function stopRecording() {
  if (!isRecording) return;

  isRecording = false;
  micBtn.classList.remove("listening");
  micLabel.textContent = "నొక్కి మాట్లాడండి";
  clearTimeout(recordTimer);

  if (recognition) {
    try {
      recognition.stop();
    } catch (_) {
      /* ignore */
    }
  }

  if (mediaRecorder && mediaRecorder.state !== "inactive") {
    setStatus("మీ మాటలు అర్థం చేసుకుంటున్నాను...");
    mediaRecorder.stop();
  }
}

async function processRecording() {
  if (!audioChunks.length) {
    setStatus("ఏమీ వినపడలేదు — మళ్లీ మాట్లాడండి");
    setLiveText("");
    return;
  }

  isProcessing = true;
  updateMicState();

  try {
    const blob = new Blob(audioChunks, { type: "audio/webm" });
    const wavBlob = await blobToWav(blob);
    let text = await transcribeOnServer(wavBlob);

    if (!text && browserTranscript) {
      text = browserTranscript.trim();
    }

    if (text) {
      isProcessing = false;
      updateMicState();
      await sendMessage(text);
    } else {
      setStatus("వినలేకపోయాను — మళ్లీ మాట్లాడండి లేదా టైప్ చేయండి");
      setLiveText("");
    }
  } catch (err) {
    console.error(err);
    if (browserTranscript) {
      isProcessing = false;
      updateMicState();
      await sendMessage(browserTranscript);
    } else {
      setStatus("వినడంలో సమస్య — టైప్ చేసి పంపండి");
    }
  } finally {
    isProcessing = false;
    browserTranscript = "";
    updateMicState();
  }
}

async function startSession() {
  chatArea.innerHTML = "";
  stopAudio();
  stopRecording();
  canContinue = true;
  micLabel.textContent = "నొక్కి మాట్లాడండి";
  setLiveText("");
  setStatus("ప్రారంభిస్తున్నాను...");
  updateMicState();

  const res = await fetch("/api/start", { method: "POST" });
  const data = await res.json();
  sessionId = data.session_id;

  addBubble(data.message, "ai");
  await playTTS(data.message);
}

micBtn.addEventListener("click", () => {
  if (isRecording) stopRecording();
  else startRecording();
});

resetBtn.addEventListener("click", startSession);

stopBtn.addEventListener("click", () => {
  stopRecording();
  stopAudio();
  setLiveText("");
  updateMicState();
  setStatus(canContinue ? "మాట్లాడడానికి సిద్ధం" : "సంభాషణ ముగిసింది");
});

sendBtn.addEventListener("click", () => {
  const text = textInput.value;
  textInput.value = "";
  sendMessage(text);
});

textInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    sendBtn.click();
  }
});

setupBrowserRecognition();

if (!navigator.mediaDevices?.getUserMedia) {
  setStatus("Mic not supported — type your reply below");
}

startSession();
