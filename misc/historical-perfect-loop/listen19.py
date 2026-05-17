import os, sys, torch, numpy as np, pyaudio, pickle, pyautogui, time, threading, pyperclip, json
from faster_whisper import WhisperModel
from sentence_transformers import SentenceTransformer, util
from eff_word_net.engine import HotwordDetector
from eff_word_net.audio_processing import ResamplingAudioHandler

# --- CONFIG ---
RATE, CHUNK = 16000, 1024
PROFILE_FILE = "nuclear_config.pkl"
WHISPER_MODEL = "distil-large-v3"
# Hotword Pfade für EfficientWord-Net
HW_DATA_DIR = "./hotword_data"
os.makedirs(HW_DATA_DIR, exist_ok=True)

# --- ENGINES ---
bot_says_v = lambda t: os.system(f"say -v 'Viktor' '{t}' &")
print("TARS/TONY/MAUSI Hybrid Engine fahrt hoch...")
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=8)
intent_model = SentenceTransformer('all-MiniLM-L6-v2')
vad_model, _ = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')

class NuclearSystem:
    def __init__(self):
        self.vx, self.vy = 0, 0
        self.detectors = {} # EfficientWord-Net Instanzen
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

    def load_detectors(self):
        """Lädt EWN Detectors für die Haupt-Trigger."""
        for name in ["alfred", "tony", "mausi", "stopp"]:
            ref_path = f"{HW_DATA_DIR}/{name}_ref.json"
            if os.path.exists(ref_path):
                self.detectors[name] = HotwordDetector(
                    hotword=name, reference_file=ref_path, threshold=0.7
                )

# --- SETUP (Hands-Free & EWN Integration) ---
def run_setup(stream, nuclear):
    bot_says_v("Setup aktiv. Ich erstelle jetzt neuronale Abbilder deiner Stimme.")
    targets = ["alfred", "tony", "mausi", "nord", "süd", "ost", "west", "stopp"]
    
    for t in targets:
        bot_says_v(f"Sprich deutlich: {t}")
        # Flush Buffer
        for _ in range(10): stream.read(CHUNK, exception_on_overflow=False)
        
        triggered = False
        while not triggered:
            if stream.get_read_available() >= CHUNK:
                if np.max(np.abs(np.frombuffer(stream.read(CHUNK, False), dtype=np.int16))) > 7000:
                    triggered = True
        
        print(f"REC {t}...")
        # EWN braucht ca. 1.5s Audio
        frames = [stream.read(CHUNK, False) for _ in range(int(RATE/CHUNK * 1.5))]
        audio_int16 = np.frombuffer(b"".join(frames), dtype=np.int16)
        
        # Wir speichern das für EWN als JSON Referenz (Few-Shot)
        # Hier nutzen wir den internen ResamplingHandler von EWN
        from eff_word_net.utils import generate_reference
        ref_path = f"{HW_DATA_DIR}/{t}_ref.json"
        generate_reference(audio_int16, ref_path) 
        
        os.system("afplay /System/Library/Sounds/Tink.aiff &")
        time.sleep(0.5)

    bot_says_v("Training beendet. System scharf.")

def main():
    nuclear = NuclearSystem()
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)

    # Prüfen ob Referenzen da sind
    if not os.path.exists(f"{HW_DATA_DIR}/alfred_ref.json"):
        run_setup(stream, nuclear)
    
    nuclear.load_detectors()
    bot_says_v("System Online, Sir.")

    persona, recorded_chunks = None, []

    while True:
        try:
            data = stream.read(CHUNK, exception_on_overflow=False)
            audio_int16 = np.frombuffer(data, dtype=np.int16)
            
            # 1. EWN TRIGGER CHECK (Alfred, Tony, Mausi, Stopp)
            for name, detector in nuclear.detectors.items():
                if detector.score(audio_int16) > 0.7:
                    if name == "stopp":
                        nuclear.vx = nuclear.vy = 0
                        nuclear.active_dirs.clear()
                    elif name in ["alfred", "tony", "mausi"]:
                        persona = name.upper()
                        nuclear.vx = nuclear.vy = 0
                        os.system("afplay /System/Library/Sounds/Submarine.aiff &")
                    elif name in ["nord", "süd", "ost", "west"]:
                        nuclear.active_dirs.add(name)
                        threading.Timer(0.4, lambda n=name: nuclear.active_dirs.discard(n)).start()
            
            # 2. WHISPER SEMANTIK (Wenn Persona aktiv)
            if persona:
                recorded_chunks.append(data)
                # VAD-basierter Cutoff
                prob = vad_model(torch.from_numpy(audio_int16.astype(np.float32)/32768.0), RATE).item()
                if prob < 0.3 and len(recorded_chunks) > 15:
                    audio_cmd = np.frombuffer(b"".join(recorded_chunks), dtype=np.int16).astype(np.float32)/32768.0
                    res, _ = whisper.transcribe(audio_cmd, language="de", beam_size=1)
                    text = " ".join([s.text for s in res]).strip()
                    
                    if text:
                        if persona == "TONY":
                            pyperclip.copy(text); pyautogui.hotkey('command', 'v')
                        elif persona == "MAUSI":
                            if "klick" in text.lower(): pyautogui.click()
                        os.system("afplay /System/Library/Sounds/Glass.aiff &")
                    
                    persona, recorded_chunks = None, []

        except Exception: continue

if __name__ == "__main__":
    main()
