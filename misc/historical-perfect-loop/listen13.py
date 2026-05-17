import os, torch, numpy as np, pyaudio, librosa, pickle, pyautogui, time, threading, pyperclip
from faster_whisper import WhisperModel
from sentence_transformers import SentenceTransformer, util
from scipy.spatial.distance import cosine

# --- CONFIG ---
RATE, CHUNK = 16000, 1024
PROFILE_FILE = "nuclear_config.pkl"
WHISPER_MODEL = "distil-large-v3"
MAX_SILENCE_CHUNKS = 4 
FRICTION, IMPULSE = 0.90, 50

# --- BOT & SOUNDS ---
def bot_says(text, voice="Anna"):
    os.system(f"say -v '{voice}' '{text.replace('\'', '')}' &")

def play(sound="bip"):
    s = {"bip": "Tink", "done": "Glass", "go": "Morse"}
    os.system(f"afplay /System/Library/Sounds/{s.get(sound, 'Tink')}.aiff &")

# --- ENGINES ---
print("Lade M2 Pro Triple-Engine (Alfred, Tony, Mausi)...")
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=8)
intent_model = SentenceTransformer('all-MiniLM-L6-v2')
vad_model, _ = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')

# --- KINETIC MOUSE (MAUSI LAYER) ---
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
            
            if dx != 0 and dy != 0: # Diagonale Normierung
                dx *= 0.707; dy *= 0.707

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

# --- SETUP (HANDS-FREE) ---
def run_setup(stream):
    bot_says("Hallo Chrischi. Wir eichen jetzt Alfred, Tony und Mausi. Sprich mir einfach nach.")
    profiles = {}
    targets = ["ALFRED", "TONY", "MAUSI", "nord", "süd", "ost", "west", "stopp"]
    for t in targets:
        bot_says(f"Bitte jetzt: {t}", voice="Anna")
        triggered = False
        while not triggered:
            data = stream.read(CHUNK, False)
            if np.max(np.abs(np.frombuffer(data, dtype=np.int16))) > 6000: triggered = True
        frames = [data] + [stream.read(CHUNK, False) for _ in range(int(RATE/CHUNK * 1.2))]
        audio = np.frombuffer(b"".join(frames), dtype=np.int16).astype(np.float32) / 32768.0
        profiles[t] = np.mean(librosa.feature.mfcc(y=audio, sr=RATE, n_mfcc=13), axis=1)
        play("done")
        time.sleep(0.5)
    with open(PROFILE_FILE, "wb") as f: pickle.dump(profiles, f)
    bot_says("Setup fertig. Viel Spaß beim Steuern.")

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
        "doppel": lambda: pyautogui.doubleClick(),
        "enter": lambda: pyautogui.press('enter'),
        "kopieren": lambda: pyautogui.hotkey('command', 'c'),
        "einfügen": lambda: pyautogui.hotkey('command', 'v')
    }
    macro_list = list(macros.keys())
    macro_embs = intent_model.encode(macro_list, convert_to_tensor=True)

    bot_says("Online.")
    persona, recorded_chunks, silent_chunks = None, [], 0

    while True:
        try:
            data = stream.read(CHUNK, False)
            audio_f = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
            prob = vad_model(torch.from_numpy(audio_f), RATE).item()

            if prob > 0.45 and not persona:
                mfcc = np.mean(librosa.feature.mfcc(y=audio_f, sr=RATE, n_mfcc=13), axis=1)
                best_match, min_dist = None, 1.0
                for k, v in profiles.items():
                    dist = cosine(mfcc, v)
                    if dist < min_dist: min_dist, best_match = dist, k
                
                if min_dist < 0.15:
                    if best_match in ["ALFRED", "TONY"]:
                        persona = best_match
                        play("bip")
                        if persona == "ALFRED": bot_says("Ja?")
                    elif best_match == "MAUSI":
                        play("go") # Mausi hat einen eigenen Sound
                    else:
                        mouse.push(best_match)
                    continue

            if persona:
                recorded_chunks.append(data)
                if prob < 0.35: silent_chunks += 1
                else: silent_chunks = 0
                if silent_chunks > MAX_SILENCE_CHUNKS:
                    audio_cmd = np.frombuffer(b"".join(recorded_chunks), dtype=np.int16).astype(np.float32) / 32768.0
                    res, _ = whisper.transcribe(audio_cmd, language="de", beam_size=1)
                    text = " ".join([s.text for s in res]).strip().lower()
                    if text:
                        if persona == "ALFRED" and "menü" in text:
                            bot_says("Ich bin Alfred. Tony tippt für dich, Mausi bewegt den Zeiger. Benutze Vokale zum Navigieren.")
                        else: # TONY Logik
                            hits = util.semantic_search(intent_model.encode(text, convert_to_tensor=True), macro_embs, top_k=1)
                            if hits[0][0]['score'] > 0.7:
                                macros[macro_list[hits[0][0]['corpus_id']]]()
                            else:
                                pyperclip.copy(text); pyautogui.hotkey('command', 'v')
                        play("done")
                    persona, recorded_chunks, silent_chunks = None, [], 0
        except Exception: continue

if __name__ == "__main__":
    main()
