import os, sys, torch, numpy as np, pyaudio, librosa, pickle, pyautogui, time, threading, pyperclip
from faster_whisper import WhisperModel
from sentence_transformers import SentenceTransformer, util
from scipy.spatial.distance import cosine

# --- CONFIG ---
RATE, CHUNK = 16000, 1024
PROFILE_FILE = "nuclear_config.pkl" # Enthält Vokale + Custom Hotkeys
WHISPER_MODEL = "distil-large-v3"
MAX_SILENCE_CHUNKS = 4  # 0.3s Speed-Cutoff

# --- INIT ENGINES ---
print("Lade M2 Pro AI-Stack (Whisper + Sentence-LLM)...")
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=8)
# Das Mini-LLM für semantisches Verständnis (ca. 40MB)
intent_model = SentenceTransformer('all-MiniLM-L6-v2')
vad_model, _ = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')

def say(text):
    os.system(f"say -v 'Anna' '{text}' &")

def notify(title, msg=''):
    os.system(f'osascript -e \'display notification "{msg}" with title "{title}"\'')

# --- KINETIC MOUSE ---
class KineticMouse:
    def __init__(self):
        self.vx, self.vy = 0, 0
        pyautogui.PAUSE = 0
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            if abs(self.vx) > 0.1 or abs(self.vy) > 0.1:
                pyautogui.moveRel(int(self.vx), int(self.vy), _pause=False)
                self.vx *= 0.90; self.vy *= 0.90
            time.sleep(1/60)

    def push(self, cmd):
        d = 50 * 0.707
        m = {"nordwest": (-d, -d), "nordost": (d, -d), "südwest": (-d, d), "südost": (d, d),
             "nord": (0, -50), "süd": (0, 50), "ost": (50, 0), "west": (-50, 0), "stopp": (0, 0)}
        if cmd in m:
            if cmd == "stopp": self.vx, self.vy = 0, 0
            else: dx, dy = m[cmd]; self.vx += dx; self.vy += dy

# --- INTENT & HOTKEY ENGINE ---
class NuclearIntent:
    def __init__(self):
        self.default_actions = {
            "klick": lambda: pyautogui.click(),
            "rechtsklick": lambda: pyautogui.rightClick(),
            "doppelklick": lambda: pyautogui.doubleClick(),
            "tapp": lambda: pyautogui.hotkey('command', 'tab'),
            "kopieren": lambda: pyautogui.hotkey('command', 'c'),
            "einfügen": lambda: pyautogui.hotkey('command', 'v'),
            "zurück": lambda: pyautogui.hotkey('command', 'z')
        }
        self.custom_hotkeys = {} # Wird via Sprache gefüllt

    def match_and_execute(self, text):
        t = text.lower().strip()
        all_keys = list(self.default_actions.keys()) + list(self.custom_hotkeys.keys())
        
        if not all_keys: return False
        
        # LLM Semantic Match
        embeddings = intent_model.encode(all_keys, convert_to_tensor=True)
        query_emb = intent_model.encode(t, convert_to_tensor=True)
        hits = util.semantic_search(query_emb, embeddings, top_k=1)[0]
        
        if hits['score'] > 0.7:
            matched_key = all_keys[hits['corpus_id']]
            print(f"[LLM] Intent: {matched_key} (Score: {hits['score']:.2f})")
            
            if matched_key in self.default_actions:
                self.default_actions[matched_key]()
            return True
        return False

# --- MAIN ---
def main():
    mouse = KineticMouse()
    intent_engine = NuclearIntent()
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)

    # Profil-Check (Vokale & Snapshots)
    if os.path.exists(PROFILE_FILE):
        with open(PROFILE_FILE, "rb") as f: profiles = pickle.load(f)
    else:
        say("Hallo Chrischi. Bitte starte das Setup für deine Vokale.")
        # Setup Logik hier wie in listen10...
        profiles = {} 

    say("System online. Ich höre zu.")
    is_speaking, recorded_chunks, silent_chunks = False, [], 0

    while True:
        try:
            data = stream.read(CHUNK, False)
            audio_f = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
            prob = vad_model(torch.from_numpy(audio_f), RATE).item()
            
            if prob > 0.4:
                # 1. FAST MATCH (Vektor/Vokale)
                mfcc = np.mean(librosa.feature.mfcc(y=audio_f, sr=RATE, n_mfcc=13), axis=1)
                best_cmd, min_dist = None, 1.0
                for cmd, vec in profiles.items():
                    dist = cosine(mfcc, vec)
                    if dist < min_dist: min_dist, best_cmd = dist, cmd
                
                if min_dist < 0.15:
                    if best_cmd == "tony":
                        mouse.vx, mouse.vy = 0, 0
                        os.system("afplay /System/Library/Sounds/Tink.aiff &")
                        is_speaking = True
                    else:
                        mouse.push(best_cmd)
                    continue

            if is_speaking:
                recorded_chunks.append(data)
                if prob < 0.3: silent_chunks += 1
                else: silent_chunks = 0
                
                if silent_chunks > MAX_SILENCE_CHUNKS:
                    audio_cmd = np.frombuffer(b"".join(recorded_chunks), dtype=np.int16).astype(np.float32) / 32768.0
                    segments, _ = whisper.transcribe(audio_cmd, language="de", beam_size=1, temperature=0)
                    text = " ".join([s.text for s in segments]).strip()
                    
                    if text:
                        # 2. SEMANTIC MATCH (LLM)
                        if not intent_engine.match_and_execute(text):
                            # Fallback: Mouse-First Clipboard Injection
                            pyperclip.copy(text)
                            pyautogui.hotkey('command', 'v')
                        
                        os.system("afplay /System/Library/Sounds/Glass.aiff &")
                    
                    is_speaking, silent_chunks, recorded_chunks = False, 0, []

        except Exception: continue

if __name__ == "__main__":
    main()
