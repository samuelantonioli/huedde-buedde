# ❯ python3 -m piper.download_voices de_DE-thorsten-medium

import os, sys, torch, numpy as np, pyaudio, librosa, pickle, pyautogui, time, threading, pyperclip
from faster_whisper import WhisperModel
from sentence_transformers import SentenceTransformer, util
from scipy.spatial.distance import cosine
from scipy.signal import butter, lfilter

# --- OFFLINE & PERFORMANCE ---
os.environ['TRANSFORMERS_OFFLINE'] = '1'
os.environ['TOKENIZERS_PARALLELISM'] = 'false'

# --- CONFIG ---
RATE, CHUNK = 16000, 1024
PROFILE_FILE = "nuclear_config.pkl"
WHISPER_MODEL = "distil-large-v3"
MAX_SILENCE_CHUNKS = 4 
FRICTION, IMPULSE = 0.90, 50

# --- BOT SPEECH (BATMAN/VIKTOR STYLE) ---
def bot_says(text, wait=True):
    """Sequenzielle Ansage mit der tiefen Viktor-Stimme."""
    print(f"[ALFRED]: {text}")
    clean_text = text.replace("'", "")
    cmd = f"say -v 'Viktor' '{clean_text}'"
    if not wait: cmd += " &"
    os.system(cmd)

def play(sound="bip"):
    s = {"bip": "Tink", "done": "Glass", "go": "Morse"}
    os.system(f"afplay /System/Library/Sounds/{s.get(sound, 'Tink')}.aiff &")

# --- ENGINES ---
bot_says("Initialisiere High-Speed-System auf M 2 Pro.")
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=8)
intent_model = SentenceTransformer('all-MiniLM-L6-v2')
vad_model, _ = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')

# --- KINETIC MOUSE (MAUSI) ---
class KineticMouse:
    def __init__(self):
        self.vx, self.vy = 0, 0
        self.active_dirs = set()
        pyautogui.PAUSE = 0
        threading.Thread(target=self._physics, daemon=True).start()

    def _physics(self):
        while True:
            dx, dy = 0, 0
            if "nord" in self.active_dirs: dy -= 1
            if "süd" in self.active_dirs:  dy += 1
            if "ost" in self.active_dirs:  dx += 1
            if "west" in self.active_dirs: dx -= 1
            
            if dx != 0 and dy != 0: dx *= 0.707; dy *= 0.707
            self.vx += dx * IMPULSE * 0.2
            self.vy += dy * IMPULSE * 0.2

            if abs(self.vx) > 0.1 or abs(self.vy) > 0.1:
                pyautogui.moveRel(int(self.vx), int(self.vy), _pause=False)
                self.vx *= FRICTION; self.vy *= FRICTION
            time.sleep(1/60)

    def push(self, direction):
        if direction == "stopp":
            self.vx, self.vy = 0, 0
            self.active_dirs.clear()
        else:
            self.active_dirs.add(direction)
            threading.Timer(0.3, lambda: self.active_dirs.discard(direction)).start()

# --- SETUP MODUS ---
def run_setup(stream):
    bot_says("Hallo Chrischi. Ich bin Alfred.")
    bot_says("Wir eichen jetzt deine Stimme. Sprich mir einfach nach.")
    profiles = {}
    targets = ["ALFRED", "TONY", "MAUSI", "nord", "süd", "ost", "west", "stopp"]
    for t in targets:
        bot_says(f"Bitte ein Signal für: {t}")
        # Buffer Flush gegen Echo
        while stream.get_read_available() > 0: stream.read(stream.get_read_available(), False)
        
        triggered = False
        while not triggered:
            data = stream.read(CHUNK, False)
            if np.max(np.abs(np.frombuffer(data, dtype=np.int16))) > 7000: triggered = True
        
        frames = [stream.read(CHUNK, False) for _ in range(int(RATE/CHUNK * 1.2))]
        audio = np.frombuffer(b"".join(frames), dtype=np.int16).astype(np.float32) / 32768.0
        profiles[t] = np.mean(librosa.feature.mfcc(y=audio, sr=RATE, n_mfcc=13), axis=1)
        play("done")
        time.sleep(0.5)
    with open(PROFILE_FILE, "wb") as f: pickle.dump(profiles, f)
    bot_says("Eichung beendet. Ich bin bereit.")

# --- MAIN CONTROLLER ---
def main():
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)
    if not os.path.exists(PROFILE_FILE): run_setup(stream)
    with open(PROFILE_FILE, "rb") as f: profiles = pickle.load(f)

    mouse = KineticMouse()
    macros = {
        "fenster wechsel": lambda: pyautogui.hotkey('command', 'tab'),
        "fenster zurück": lambda: pyautogui.hotkey('command', 'shift', 'tab'),
        "klick": lambda: pyautogui.click(),
        "doppelklick": lambda: pyautogui.doubleClick(),
        "enter": lambda: pyautogui.press('enter'),
        "kopieren": lambda: pyautogui.hotkey('command', 'c'),
        "einfügen": lambda: pyautogui.hotkey('command', 'v'),
        "zurück": lambda: pyautogui.hotkey('command', 'z')
    }
    m_list, m_embs = list(macros.keys()), intent_model.encode(list(macros.keys()), convert_to_tensor=True)

    bot_says("Online.", wait=False)
    persona, recorded_chunks, silent_chunks = None, [], 0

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
                        persona = best
                        play("bip")
                        if persona == "ALFRED": bot_says("Ja, Sir?", wait=False)
                        mouse.vx, mouse.vy = 0, 0
                    elif best == "MAUSI": play("go")
                    else: mouse.push(best)
                    continue

            if persona:
                recorded_chunks.append(data)
                if prob < 0.35: silent_chunks += 1
                else: silent_chunks = 0
                if silent_chunks > MAX_SILENCE_CHUNKS:
                    audio_cmd = np.frombuffer(b"".join(recorded_chunks), dtype=np.int16).astype(np.float32) / 32768.0
                    res, _ = whisper.transcribe(audio_cmd, language="de", beam_size=1, temperature=0)
                    text = " ".join([s.text for s in res]).strip().lower()
                    
                    if text:
                        if persona == "ALFRED" and "menü" in text:
                            bot_says("Ich biete Navigation über Mausi, Tippen über Tony und Rat über mich.")
                        else: # TONY LOGIK
                            hits = util.semantic_search(intent_model.encode(text, convert_to_tensor=True), m_embs, top_k=1)
                            if hits[0]['score'] > 0.7:
                                macros[m_list[hits[0]['corpus_id']]]()
                            else:
                                pyperclip.copy(text); pyautogui.hotkey('command', 'v')
                        play("done")
                    persona, recorded_chunks, silent_chunks = None, [], 0
        except Exception: continue

if __name__ == "__main__":
    main()
