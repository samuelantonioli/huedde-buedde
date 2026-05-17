import os, sys, torch, numpy as np, pyaudio, librosa, pickle, pyautogui, time, threading, pyperclip
from faster_whisper import WhisperModel
from sentence_transformers import SentenceTransformer, util
from scipy.spatial.distance import cosine

# --- CORE CONFIG ---
RATE, CHUNK = 16000, 1024
PROFILE_FILE = "nuclear_config.pkl"
WHISPER_MODEL = "distil-large-v3"
MAX_SILENCE_CHUNKS = 4 # 0.3s Cutoff
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0

# --- ENGINES ---
print("Initialisiere NuclearOS Engine...")
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=8)
intent_model = SentenceTransformer('all-MiniLM-L6-v2')
vad_model, _ = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')

def notify(title, msg=''):
    os.system(f'osascript -e \'display notification "{msg}" with title "{title}"\'')

def play(name):
    sounds = {"bip": "/System/Library/Sounds/Tink.aiff", "done": "/System/Library/Sounds/Glass.aiff"}
    os.system(f"afplay {sounds[name]} &")

# --- KINETIC ENGINE (MAUSI LAYER) ---
class KineticMouse:
    def __init__(self):
        self.vx, self.vy = 0, 0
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

# --- MACRO ENGINE (TONY & MAUSI HYBRID) ---
class MacroEngine:
    def __init__(self):
        self.actions = {
            # TONY (Tastatur / Nav)
            "tapp": lambda: pyautogui.hotkey('command', 'tab'),
            "tapp zurück": lambda: pyautogui.hotkey('command', 'shift', 'tab'),
            "wort links": lambda: pyautogui.hotkey('option', 'left'),
            "wort rechts": lambda: pyautogui.hotkey('option', 'right'),
            "zeile start": lambda: pyautogui.hotkey('command', 'left'),
            "zeile ende": lambda: pyautogui.hotkey('command', 'right'),
            "zurück": lambda: pyautogui.hotkey('command', 'z'),
            "alles": lambda: pyautogui.hotkey('command', 'a'),
            # MAUSI (Maus Aktionen)
            "klick": lambda: pyautogui.click(),
            "rechtsklick": lambda: pyautogui.rightClick(),
            "doppelklick": lambda: pyautogui.doubleClick(),
            "scroll hoch": lambda: pyautogui.scroll(10),
            "scroll runter": lambda: pyautogui.scroll(-10),
            # SYSTEM
            "desktop links": lambda: pyautogui.hotkey('control', 'left'),
            "desktop rechts": lambda: pyautogui.hotkey('control', 'right')
        }
        self.keys = list(self.actions.keys())
        self.embeddings = intent_model.encode(self.keys, convert_to_tensor=True)

    def run(self, text):
        t = text.lower().strip()
        query_emb = intent_model.encode(t, convert_to_tensor=True)
        hits = util.semantic_search(query_emb, self.embeddings, top_k=1)
        if hits[0][0]['score'] > 0.7:
            key = self.keys[hits[0][0]['corpus_id']]
            self.actions[key]()
            notify("Aktion ausgeführt", key)
            return True
        return False

# --- MAIN CONTROLLER ---
def main():
    mouse, macros = KineticMouse(), MacroEngine()
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)

    if not os.path.exists(PROFILE_FILE):
        print("Profile fehlen. Starte Eichung für Vokale und 'TONY' + 'MAUSI'...")
        return

    with open(PROFILE_FILE, "rb") as f: profiles = pickle.load(f)

    os.system('clear')
    notify("NuclearOS", "System Online - Focus: Chrischi")
    
    is_speaking, recorded_chunks, silent_chunks = False, [], 0

    while True:
        try:
            data = stream.read(CHUNK, False)
            audio_f = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
            prob = vad_model(torch.from_numpy(audio_f), RATE).item()
            
            # 1. FAST PATH (Vektor / Vokale / Hotwords)
            if prob > 0.4 and not is_speaking:
                mfcc = np.mean(librosa.feature.mfcc(y=audio_f, sr=RATE, n_mfcc=13), axis=1)
                best_cmd, min_dist = None, 1.0
                for cmd, vec in profiles.items():
                    dist = cosine(mfcc, vec)
                    if dist < min_dist: min_dist, best_cmd = dist, cmd
                
                if min_dist < 0.15:
                    if best_cmd in ["tony", "mausi"]:
                        mouse.vx, mouse.vy = 0, 0
                        play("bip")
                        is_speaking = True
                    else:
                        mouse.push(best_cmd)
                    continue

            # 2. WHISPER SEMANTIC LAYER (HELO Handshake)
            if is_speaking:
                recorded_chunks.append(data)
                if prob < 0.3: silent_chunks += 1
                else: silent_chunks = 0
                
                if silent_chunks > MAX_SILENCE_CHUNKS:
                    audio_cmd = np.frombuffer(b"".join(recorded_chunks), dtype=np.int16).astype(np.float32) / 32768.0
                    res, _ = whisper.transcribe(audio_cmd, language="de", beam_size=1, temperature=0)
                    text = " ".join([s.text for s in res]).strip()
                    
                    if text:
                        if not macros.run(text):
                            # Mouse-First: Clipboard-Injection
                            pyperclip.copy(text)
                            pyautogui.hotkey('command', 'v')
                        play("done")
                    
                    is_speaking, silent_chunks, recorded_chunks = False, 0, []
                    
        except Exception as e:
            continue

if __name__ == "__main__":
    main()
