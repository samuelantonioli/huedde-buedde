import os, sys, torch, numpy as np, pyaudio, librosa, pickle, pyautogui, time, threading, pyperclip
from faster_whisper import WhisperModel
from sentence_transformers import SentenceTransformer, util
from scipy.spatial.distance import cosine

# --- OFFLINE MODE & SILENCE WARNINGS ---
os.environ['TRANSFORMERS_OFFLINE'] = '1'
os.environ['TOKENIZERS_PARALLELISM'] = 'false'

# --- CONFIG ---
RATE, CHUNK = 16000, 1024
PROFILE_FILE = "nuclear_config.pkl"
WHISPER_MODEL = "distil-large-v3"
MAX_SILENCE_CHUNKS = 4 

def bot_says(text, voice="Anna"):
    """Alfred spricht."""
    print(f"[ALFRED]: {text}")
    os.system(f"say -v '{voice}' '{text.replace("'", "")}' &")

# --- ENGINES ---
bot_says("Ich fahre die Triebwerke hoch. M 2 Pro Energie bereit.")
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=8)
intent_model = SentenceTransformer('all-MiniLM-L6-v2')
vad_model, _ = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')

class KineticMouse:
    def __init__(self):
        self.vx, self.vy = 0, 0
        self.active_dirs = set()
        pyautogui.PAUSE = 0
        threading.Thread(target=self._physics, daemon=True).start()

    def _loop_physics(self): # Damping logic
        while True:
            dx, dy = 0, 0
            if "nord" in self.active_dirs: dy -= 1
            if "süd" in self.active_dirs:  dy += 1
            if "ost" in self.active_dirs:  dx += 1
            if "west" in self.active_dirs: dx -= 1
            if dx != 0 and dy != 0: dx *= 0.707; dy *= 0.707
            self.vx += dx * 12; self.vy += dy * 12
            if abs(self.vx) > 0.1 or abs(self.vy) > 0.1:
                pyautogui.moveRel(int(self.vx), int(self.vy), _pause=False)
                self.vx *= 0.90; self.vy *= 0.90
            time.sleep(1/60)

    def push(self, direction):
        if direction == "stopp": 
            self.vx, self.vy = 0, 0
            self.active_dirs.clear()
        else:
            self.active_dirs.add(direction)
            threading.Timer(0.3, lambda: self.active_dirs.discard(direction)).start()

def run_setup(stream):
    """Alfred führt durch die Eichung."""
    bot_says("Hallo Chrischi. Ich bin Alfred, dein neuer Butler. Wir eichen jetzt deine Stimme, damit Tony und Mausi wissen, was zu tun ist.")
    profiles = {}
    # Die Reihenfolge der Eichung
    targets = ["ALFRED", "TONY", "MAUSI", "nord", "süd", "ost", "west", "stopp"]
    
    for t in targets:
        time.sleep(1)
        bot_says(f"Gib mir ein Signal für {t}.")
        
        # Auto-Trigger bei Stimme
        triggered = False
        while not triggered:
            data = stream.read(CHUNK, False)
            if np.max(np.abs(np.frombuffer(data, dtype=np.int16))) > 7000: 
                triggered = True
        
        print(f"Lerne {t}...")
        frames = [stream.read(CHUNK, False) for _ in range(int(RATE/CHUNK * 1.5))]
        audio = np.frombuffer(b"".join(frames), dtype=np.int16).astype(np.float32) / 32768.0
        profiles[t] = np.mean(librosa.feature.mfcc(y=audio, sr=RATE, n_mfcc=13), axis=1)
        os.system("afplay /System/Library/Sounds/Tink.aiff &")
        
    with open(PROFILE_FILE, "wb") as f: pickle.dump(profiles, f)
    bot_says("Exzellent. Das Training ist abgeschlossen. Ich bin bereit für deine Befehle.")

def main():
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)
    
    if not os.path.exists(PROFILE_FILE):
        run_setup(stream)
    
    with open(PROFILE_FILE, "rb") as f: profiles = pickle.load(f)
    
    mouse = KineticMouse()
    threading.Thread(target=mouse._loop_physics, daemon=True).start()
    
    # Macros für Tony
    macros = {
        "tapp": lambda: pyautogui.hotkey('command', 'tab'),
        "tapp zurück": lambda: pyautogui.hotkey('command', 'shift', 'tab'),
        "klick": lambda: pyautogui.click(),
        "doppelklick": lambda: pyautogui.doubleClick(),
        "enter": lambda: pyautogui.press('enter'),
        "kopieren": lambda: pyautogui.hotkey('command', 'c'),
        "einfügen": lambda: pyautogui.hotkey('command', 'v'),
        "löschen": lambda: pyautogui.press('backspace')
    }
    m_keys = list(macros.keys())
    m_embs = intent_model.encode(m_keys, convert_to_tensor=True)

    persona, recorded_chunks, silent_chunks = None, [], 0
    bot_says("System aktiv. Alfred hört zu.")

    while True:
        try:
            data = stream.read(CHUNK, False)
            audio_f = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
            prob = vad_model(torch.from_numpy(audio_f), RATE).item()

            # 1. PERSONA / VEKTOR MATCH
            if prob > 0.45 and not persona:
                mfcc = np.mean(librosa.feature.mfcc(y=audio_f, sr=RATE, n_mfcc=13), axis=1)
                best_k, min_d = None, 1.0
                for k, v in profiles.items():
                    d = cosine(mfcc, v)
                    if d < min_d: min_d, best_k = d, k
                
                if min_d < 0.15:
                    if best_k in ["ALFRED", "TONY"]:
                        persona = best_k
                        os.system("afplay /System/Library/Sounds/Tink.aiff &")
                        if persona == "ALFRED": bot_says("Ja, Sir?")
                    elif best_k == "MAUSI":
                        os.system("afplay /System/Library/Sounds/Morse.aiff &")
                    else:
                        mouse.push(best_k)
                    continue

            # 2. WHISPER LOGIK (Persona aktiv)
            if persona:
                recorded_chunks.append(data)
                if prob < 0.35: silent_chunks += 1
                else: silent_chunks = 0
                
                if silent_chunks > MAX_SILENCE_CHUNKS:
                    audio_cmd = np.frombuffer(b"".join(recorded_chunks), dtype=np.int16).astype(np.float32) / 32768.0
                    res, _ = whisper.transcribe(audio_cmd, language="de", beam_size=1)
                    text = " ".join([s.text for s in res]).strip().lower()
                    
                    if text:
                        if persona == "ALFRED":
                            # Alfred Wortwitz/Beratung
                            if "wer bist du" in text: bot_says("Ich bin dein digitaler Butler. Ich kümmere mich um den Verstand, Tony macht die Arbeit.")
                            elif "menü" in text: bot_says("Wir haben Navigation über Mausi, Tippen über Tony und intelligente Befehle über mich.")
                            else: bot_says("Ein interessanter Gedanke, Chrischi. Leider ist mein lokaler Speicher zu klein für echte Philosophie.")
                        else: # TONY Logik
                            hits = util.semantic_search(intent_model.encode(text, convert_to_tensor=True), m_embs, top_k=1)
                            if hits[0][0]['score'] > 0.7:
                                macros[m_keys[hits[0][0]['corpus_id']]]()
                            else:
                                pyperclip.copy(text); pyautogui.hotkey('command', 'v')
                        os.system("afplay /System/Library/Sounds/Glass.aiff &")
                    
                    persona, recorded_chunks, silent_chunks = None, [], 0
        except Exception: continue

if __name__ == "__main__":
    main()
