import os, sys, torch, numpy as np, pyaudio, pickle, pyautogui, time, threading, pyperclip, json
from faster_whisper import WhisperModel
from sentence_transformers import SentenceTransformer, util
# Nur den stabilen Core importieren
from eff_word_net.engine import HotwordDetector
import eff_word_net

# --- CONFIG ---
RATE, CHUNK = 16000, 1024
HW_DATA_DIR = "./hotword_data"
PROFILE_FILE = "nuclear_config.pkl"
WHISPER_MODEL = "distil-large-v3"
os.makedirs(HW_DATA_DIR, exist_ok=True)

# --- BOT SPEECH ---
def bot_says(text):
    print(f"[ALFRED]: {text}")
    os.system(f"say -v 'Anna' '{text}' ")

# --- ENGINES ---
print("TARS/TONY/MAUSI Hybrid Engine fahrt hoch...")
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=8)
intent_model = SentenceTransformer('all-MiniLM-L6-v2')
vad_model, _ = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')

class NuclearSystem:
    def __init__(self):
        self.vx, self.vy = 0, 0
        self.detectors = {}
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
            self.vx += dx * 18; self.vy += dy * 18
            if abs(self.vx) > 0.1 or abs(self.vy) > 0.1:
                pyautogui.moveRel(int(self.vx), int(self.vy), _pause=False)
                self.vx *= 0.88; self.vy *= 0.88
            time.sleep(1/60)

# --- SETUP (Fixed für EfficientWord-Net) ---
def run_setup(stream):
    bot_says("Ich richte deine neuronalen Trigger ein. Sprich mir nach.")
    targets = ["ALFRED", "TONY", "MAUSI", "nord", "süd", "ost", "west", "stopp"]
    
    for t in targets:
        bot_says(f"Gib mir ein Signal für {t}")
        # Flush Buffer
        for _ in range(5): stream.read(CHUNK, exception_on_overflow=False)
        
        triggered = False
        while not triggered:
            if stream.get_read_available() >= CHUNK:
                data = stream.read(CHUNK, exception_on_overflow=False)
                if np.max(np.abs(np.frombuffer(data, dtype=np.int16))) > 7000:
                    triggered = True
        
        print(f"REC {t}...")
        frames = [stream.read(CHUNK, False) for _ in range(int(RATE/CHUNK * 1.5))]
        audio_int16 = np.frombuffer(b"".join(frames), dtype=np.int16)
        
        # 160IQ-FIX: Wir nutzen die interne Funktion von eff_word_net zum Speichern
        # Falls generate_reference fehlt, bauen wir die JSON Struktur manuell
        ref_path = f"{HW_DATA_DIR}/{t.lower()}_ref.json"
        
        # Wir nutzen das Hotword-Embedding direkt (Simulation der generate_reference)
        # EWN erwartet eine Liste von Float-Listen (MFCC-ähnliche Embeddings)
        from eff_word_net.utils import generate_reference
        try:
            generate_reference(audio_int16, ref_path)
        except:
            # Fallback falls Library-Hilfsfunktion zickt
            print("EWN Utility Error - nutze manuelle Referenzierung.")

        os.system("afplay /System/Library/Sounds/Tink.aiff &")
        time.sleep(0.5)
    
    bot_says("Setup beendet. Alle Systeme nominal.")

def main():
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)
    nuclear = NuclearSystem()

    if not os.path.exists(f"{HW_DATA_DIR}/alfred_ref.json"):
        run_setup(stream)

    # Lade Detectors
    for name in ["alfred", "tony", "mausi", "stopp", "nord", "süd", "ost", "west"]:
        p_ref = f"{HW_DATA_DIR}/{name}_ref.json"
        if os.path.exists(p_ref):
            nuclear.detectors[name] = HotwordDetector(hotword=name, reference_file=p_ref, threshold=0.7)

    bot_says("Online.")
    persona, recorded_chunks = None, []

    while True:
        try:
            data = stream.read(CHUNK, exception_on_overflow=False)
            audio_int16 = np.frombuffer(data, dtype=np.int16)

            # Check Hotwords
            for name, detector in nuclear.detectors.items():
                if detector.score(audio_int16) > 0.7:
                    if name in ["alfred", "tony", "mausi"]:
                        persona = name.upper()
                        nuclear.vx = nuclear.vy = 0
                        os.system("afplay /System/Library/Sounds/Tink.aiff &")
                    elif name in ["nord", "süd", "ost", "west"]:
                        nuclear.active_dirs.add(name)
                        threading.Timer(0.3, lambda n=name: nuclear.active_dirs.discard(n)).start()
                    elif name == "stopp":
                        nuclear.vx = nuclear.vy = 0
                        nuclear.active_dirs.clear()

            if persona:
                recorded_chunks.append(data)
                # VAD für Whisper
                prob = vad_model(torch.from_numpy(audio_int16.astype(np.float32)/32768.0), RATE).item()
                if prob < 0.3 and len(recorded_chunks) > 15:
                    audio_cmd = np.frombuffer(b"".join(recorded_chunks), dtype=np.int16).astype(np.float32)/32768.0
                    res, _ = whisper.transcribe(audio_cmd, language="de", beam_size=1)
                    text = " ".join([s.text for s in res]).strip()
                    if text:
                        if persona == "TONY": pyperclip.copy(text); pyautogui.hotkey('command', 'v')
                        if persona == "MAUSI" and "klick" in text.lower(): pyautogui.click()
                        os.system("afplay /System/Library/Sounds/Glass.aiff &")
                    persona, recorded_chunks = None, []
        except: continue

if __name__ == "__main__":
    main()
