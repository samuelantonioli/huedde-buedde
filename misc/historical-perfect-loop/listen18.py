import os, sys, torch, numpy as np, pyaudio, librosa, pickle, pyautogui, time, threading, pyperclip
from faster_whisper import WhisperModel
from sentence_transformers import SentenceTransformer, util
from scipy.spatial.distance import cosine

# --- CONFIG ---
RATE, CHUNK = 16000, 1024
PROFILE_FILE = "nuclear_config.pkl"
VISUAL_DIR = "./visual_knowledge/"
os.makedirs(VISUAL_DIR, exist_ok=True)

# --- BOT SPEECH ---
def bot_says(text, wait=True):
    print(f"[ALFRED]: {text}")
    cmd = f"say -v 'Anna' '{text.replace("'", "")}'"
    if not wait: cmd += " &"
    os.system(cmd)

# --- ENGINES ---
bot_says("Systeme werden initialisiert.", wait=False)
whisper = WhisperModel("distil-large-v3", device="cpu", compute_type="int8", cpu_threads=8)
intent_model = SentenceTransformer('all-MiniLM-L6-v2')
vad_model, _ = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')

# --- KINETIC MOUSE ---
class NuclearMouse:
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

    def learn(self, name):
        bot_says(f"Lerne {name}.")
        time.sleep(1.5)
        x, y = pyautogui.position()
        pyautogui.screenshot(f"{VISUAL_DIR}{name}.png", region=(x-50, y-50, 100, 100))

    def click_img(self, name):
        p = f"{VISUAL_DIR}{name}.png"
        if not os.path.exists(p): return
        res = pyautogui.locateCenterOnScreen(p, confidence=0.8)
        if res: pyautogui.click(res)

# --- SETUP (Hands-Free) ---
def run_setup(stream):
    bot_says("Setup Modus. Sprich mir einfach nach.")
    profiles = {}
    targets = ["ALFRED", "TONY", "MAUSI", "nord", "süd", "ost", "west", "stopp"]
    
    for t in targets:
        bot_says(f"Sage {t}")
        
        # 1. Puffer SCHONEND flashen (nicht blockierend)
        for _ in range(10): # Reicht meistens um Altlasten loszuwerden
            if stream.get_read_available() > 0:
                stream.read(CHUNK, exception_on_overflow=False)
        
        triggered = False
        print(f"Warte auf Signal für: {t}...")
        
        # 2. Trigger Loop mit kleiner Pause, um CPU nicht zu grillen
        while not triggered:
            if stream.get_read_available() >= CHUNK:
                data = stream.read(CHUNK, exception_on_overflow=False)
                audio_int16 = np.frombuffer(data, dtype=np.int16)
                if np.max(np.abs(audio_int16)) > 7000: # Pegel-Check
                    triggered = True
            else:
                time.sleep(0.01) # Kurzes Atmen für den Mac
        
        # 3. Snapshot Aufnahme
        print(f"REC {t}...")
        frames = []
        for _ in range(int(RATE / CHUNK * 1.2)):
            frames.append(stream.read(CHUNK, exception_on_overflow=False))
            
        audio_f = np.frombuffer(b"".join(frames), dtype=np.int16).astype(np.float32) / 32768.0
        profiles[t] = np.mean(librosa.feature.mfcc(y=audio_f, sr=RATE, n_mfcc=13), axis=1)
        
        os.system("afplay /System/Library/Sounds/Tink.aiff &")
        print(f"Done: {t}")
        time.sleep(0.5)

    with open(PROFILE_FILE, "wb") as f:
        pickle.dump(profiles, f)
    bot_says("Setup abgeschlossen.")


# --- MAIN ---
def main():
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)
    if not os.path.exists(PROFILE_FILE): run_setup(stream)
    with open(PROFILE_FILE, "rb") as f: profiles = pickle.load(f)

    mouse = NuclearMouse()
    macros = {"tapp": lambda: pyautogui.hotkey('command', 'tab'), "zurück": lambda: pyautogui.hotkey('command', 'z')}
    m_list, m_embs = list(macros.keys()), intent_model.encode(list(macros.keys()), convert_to_tensor=True)

    bot_says("Bereit, Sir.")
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
                    if best in ["ALFRED", "TONY", "MAUSI"]:
                        persona = best; mouse.vx = mouse.vy = 0
                        os.system("afplay /System/Library/Sounds/Submarine.aiff &")
                    else:
                        mouse.active_dirs.add(best)
                        threading.Timer(0.3, lambda b=best: mouse.active_dirs.discard(b)).start()

            if persona:
                chunks.append(data)
                if prob < 0.30 and len(chunks) > 5:
                    audio_cmd = np.frombuffer(b"".join(chunks), dtype=np.int16).astype(np.float32) / 32768.0
                    res, _ = whisper.transcribe(audio_cmd, language="de", beam_size=1)
                    text = " ".join([s.text for s in res]).strip().lower()
                    if text:
                        if persona == "MAUSI":
                            if "lerne" in text: mouse.learn(text.split("lerne")[-1].strip())
                            elif "klick auf" in text: mouse.click_img(text.split("auf")[-1].strip())
                            else: pyautogui.click()
                        elif persona == "TONY":
                            hits = util.semantic_search(intent_model.encode(text, convert_to_tensor=True), m_embs, top_k=1)
                            if hits[0]['score'] > 0.7: macros[m_list[hits[0]['corpus_id']]]()
                            else: pyperclip.copy(text); pyautogui.hotkey('command', 'v')
                        elif persona == "ALFRED": bot_says("Ich bin Ihr Butler.")
                    persona, chunks = None, []
        except Exception: continue

if __name__ == "__main__":
    main()
