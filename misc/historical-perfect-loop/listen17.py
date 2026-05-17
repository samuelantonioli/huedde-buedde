import os, torch, numpy as np, pyaudio, librosa, pickle, pyautogui, time, threading, pyperclip, subprocess
from faster_whisper import WhisperModel
from sentence_transformers import SentenceTransformer, util
from scipy.spatial.distance import cosine
from piper import PiperVoice

# --- CONFIG ---
RATE, CHUNK = 16000, 1024
PROFILE_FILE = "nuclear_config.pkl"
PIPER_MODEL = "./de_DE-thorsten-low.onnx"
VISUAL_DIR = "./visual_knowledge/"
os.makedirs(VISUAL_DIR, exist_ok=True)

# --- ENGINES INIT ---
print("Initialisiere High-Speed Engines...")
intent_model = SentenceTransformer('all-MiniLM-L6-v2')
vad_model, _ = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')
whisper = WhisperModel("distil-large-v3", device="cpu", compute_type="int8", cpu_threads=8)
voice = PiperVoice.load(PIPER_MODEL, use_cuda=False)

def bot_says(text, wait=True):
    print(f"[ALFRED]: {text}")
    def stream():
        p = pyaudio.PyAudio()
        # Multi-Speaker Fix: wir geben speaker_id=0 explizit mit
        s = p.open(format=pyaudio.paInt16, channels=1, rate=voice.config.sample_rate, output=True)
        # 160IQ-FIX: synthesize() braucht speaker_id für Multi-Speaker Modelle
        for chunk in voice.synthesize(text, speaker_id=0): 
            s.write(chunk)
        s.stop_stream(); s.close(); p.terminate()
    if wait: stream()
    else: threading.Thread(target=stream, daemon=True).start()

# --- MOUSE PHYSICS ---
class KineticMouse:
    def __init__(self):
        self.vx, self.vy = 0, 0
        self.active = set()
        threading.Thread(target=self._physics, daemon=True).start()

    def _physics(self):
        while True:
            dx, dy = 0, 0
            if "nord" in self.active: dy -= 1
            if "süd" in self.active:  dy += 1
            if "ost" in self.active:  dx += 1
            if "west" in self.active: dx -= 1
            self.vx += dx * 15; self.vy += dy * 15
            if abs(self.vx) > 0.1 or abs(self.vy) > 0.1:
                pyautogui.moveRel(int(self.vx), int(self.vy), _pause=False)
                self.vx *= 0.92; self.vy *= 0.92
            time.sleep(1/60)

# --- SETUP ---
def run_setup(stream):
    bot_says("Setup gestartet. Ich lerne deine Stimme.")
    profiles = {}
    targets = ["ALFRED", "TONY", "nord", "süd", "ost", "west", "stopp"]
    for t in targets:
        bot_says(f"Sage {t}")
        while stream.get_read_available() > 0: stream.read(stream.get_read_available(), False)
        triggered = False
        while not triggered:
            data = stream.read(CHUNK, False)
            if np.max(np.abs(np.frombuffer(data, dtype=np.int16))) > 7000: triggered = True
        frames = [data] + [stream.read(CHUNK, False) for _ in range(int(RATE/CHUNK * 1.2))]
        audio = np.frombuffer(b"".join(frames), dtype=np.int16).astype(np.float32) / 32768.0
        profiles[t] = np.mean(librosa.feature.mfcc(y=audio, sr=RATE, n_mfcc=13), axis=1)
        os.system("afplay /System/Library/Sounds/Tink.aiff &")
    with open(PROFILE_FILE, "wb") as f: pickle.dump(profiles, f)
    bot_says("Setup beendet.")

# --- MAIN ---
def main():
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)

    if not os.path.exists(PROFILE_FILE):
        run_setup(stream)
    
    with open(PROFILE_FILE, "rb") as f: 
        profiles = pickle.load(f)

    mouse = KineticMouse()
    bot_says("Online, Sir.", wait=False)
    persona, chunks = None, []

    while True:
        try:
            data = stream.read(CHUNK, False)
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
                        persona = best; bot_says("Ja?"); mouse.vx = mouse.vy = 0
                    else:
                        mouse.active.add(best); threading.Timer(0.3, lambda b=best: mouse.active.discard(b)).start()

            if persona:
                chunks.append(data)
                if prob < 0.30 and len(chunks) > 5:
                    audio_cmd = np.frombuffer(b"".join(chunks), dtype=np.int16).astype(np.float32) / 32768.0
                    res, _ = whisper.transcribe(audio_cmd, language="de", beam_size=1)
                    text = " ".join([s.text for s in res]).strip()
                    if text: 
                        pyperclip.copy(text)
                        pyautogui.hotkey('command', 'v')
                    persona, chunks = None, []
        except Exception: continue

if __name__ == "__main__":
    main()
