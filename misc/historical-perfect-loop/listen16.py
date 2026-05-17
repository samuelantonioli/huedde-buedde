#                                                                                                                                                     ❯ ppip install piper-tts
# ❯ python3 -m piper.download_voices de_DE-thorsten-medium

import os, torch, numpy as np, pyaudio, librosa, pickle, pyautogui, time, threading, pyperclip
from faster_whisper import WhisperModel
from sentence_transformers import SentenceTransformer, util
from scipy.spatial.distance import cosine
from piper import PiperVoice # Native Library Import

# --- CONFIG ---
RATE, CHUNK = 16000, 1024
PROFILE_FILE = "nuclear_config.pkl"
WHISPER_MODEL = "distil-large-v3"
PIPER_MODEL_PATH = "./de_DE-thorsten-low.onnx" # Pfad zu deinem ONNX File
MAX_SILENCE_CHUNKS = 4 

# --- PIPER TTS INIT (JARVIS-ENGINE) ---
print("Initialisiere Piper Voice...")
voice = PiperVoice.load(PIPER_MODEL_PATH, use_cuda=False) # M2 nutzt CPU/CoreML

def bot_says(text, wait=False):
    """Native Piper Synthesis Streaming."""
    print(f"[JARVIS]: {text}")
    def stream_audio():
        p = pyaudio.PyAudio()
        # Piper gibt standardmäßig 22050Hz oder 16000Hz aus (je nach Modell)
        # Thorsten-Low ist meist 16000Hz.
        stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000, output=True)
        for audio_bytes in voice.synthesize(text):
            stream.write(audio_bytes)
        stream.stop_stream()
        stream.close()
        p.terminate()

    if wait:
        stream_audio()
    else:
        threading.Thread(target=stream_audio, daemon=True).start()

# --- ENGINES ---
print("Lade M2 Pro Engines...")
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=8)
intent_model = SentenceTransformer('all-MiniLM-L6-v2')
vad_model, _ = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')

class KineticMouse:
    def __init__(self):
        self.vx, self.vy = 0, 0
        self.active_dirs = set()
        threading.Thread(target=self._physics, daemon=True).start()

    def _physics(self):
        while True:
            dx, dy = 0, 0
            if "nord" in self.active_dirs: dy -= 1
            if "süd" in self.active_dirs:  dy += 1
            if "ost" in self.active_dirs:  dx += 1
            if "west" in self.active_dirs: dx -= 1
            if dx != 0 and dy != 0: dx *= 0.707; dy *= 0.707
            self.vx += dx * 15; self.vy += dy * 15
            if abs(self.vx) > 0.1 or abs(self.vy) > 0.1:
                pyautogui.moveRel(int(self.vx), int(self.vy), _pause=False)
                self.vx *= 0.92; self.vy *= 0.92
            time.sleep(1/60)

# --- MAIN CONTROLLER ---
def main():
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)
    
    with open(PROFILE_FILE, "rb") as f: profiles = pickle.load(f)
    mouse = KineticMouse()
    
    bot_says("Systeme bereit. Ich höre zu, Sir.")

    persona, recorded_chunks, silent_chunks = None, [], 0

    while True:
        try:
            data = stream.read(CHUNK, exception_on_overflow=False)
            audio_f = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
            prob = vad_model(torch.from_numpy(audio_f), RATE).item()

            if prob > 0.45 and not persona:
                mfcc = np.mean(librosa.feature.mfcc(y=audio_f, sr=RATE, n_mfcc=13), axis=1)
                best, dist = None, 1.0
                for k, v in profiles.items():
                    d = cosine(mfcc, v)
                    if d < dist: dist, best = d, k
                
                if dist < 0.15:
                    if best in ["ALFRED", "TONY"]:
                        persona = best
                        os.system("afplay /System/Library/Sounds/Tink.aiff &")
                        if persona == "ALFRED": bot_says("Ja?")
                    elif best == "MAUSI":
                        os.system("afplay /System/Library/Sounds/Morse.aiff &")
                    else:
                        mouse.active_dirs.add(best)
                        threading.Timer(0.3, lambda b=best: mouse.active_dirs.discard(b)).start()
                    continue

            if persona:
                recorded_chunks.append(data)
                if prob < 0.35: silent_chunks += 1
                else: silent_chunks = 0
                
                if silent_chunks > MAX_SILENCE_CHUNKS:
                    audio_cmd = np.frombuffer(b"".join(recorded_chunks), dtype=np.int16).astype(np.float32) / 32768.0
                    res, _ = whisper.transcribe(audio_cmd, language="de", beam_size=1)
                    text = " ".join([s.text for s in res]).strip()
                    
                    if text:
                        # Hier: Intent-Logic oder Clipboard-Paste
                        pyperclip.copy(text)
                        pyautogui.hotkey('command', 'v')
                        bot_says("In den Fokus kopiert.", wait=False)
                    
                    persona, recorded_chunks, silent_chunks = None, [], 0

        except Exception: continue

if __name__ == "__main__":
    main()
