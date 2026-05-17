import os
import torch
import numpy as np
import pyaudio
import librosa
import pickle
import pyautogui
import time
import threading
import collections
import openwakeword
from faster_whisper import WhisperModel
from scipy.spatial.distance import cosine
from scipy.signal import butter, lfilter

# --- CONFIG ---
RATE = 16000
CHUNK = 1024 # Optimiert für M2 Buffer
PROFILE_FILE = "vowel_profiles.pkl"
WHISPER_MODEL = "distil-large-v3"
THRESHOLD_MATCH = 0.15
FRICTION = 0.92
IMPULSE = 55

# --- INIT ---
print("Initialisiere High-Speed Ohren auf M2 Pro...")
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=8)
oww_model = openwakeword.Model(inference_framework="onnx")

# Silero VAD
vad_model, utils = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')
(get_speech_timestamps, _, _, _, _) = utils

pyautogui.FAILSAFE = True

# --- TOOLS ---
def notify(title, msg=''):
    """macOS native Notification (dein samuelantonioli Stil)."""
    clean = lambda x: x.replace('"', '\\"').replace("'", "'\\''")
    os.system(f'osascript -e \'display notification "{clean(msg)}" with title "{clean(title)}"\'')

def play_sound(name):
    sounds = {"bip": "/System/Library/Sounds/Tink.aiff", "done": "/System/Library/Sounds/Glass.aiff"}
    os.system(f"afplay {sounds[name]} &")

def butter_bandpass(lowcut, highcut, fs, order=5):
    nyq = 0.5 * fs
    return butter(order, [lowcut / nyq, highcut / nyq], btype='band')

def audio_prefilter(audio_np):
    b, a = butter_bandpass(300, 4000, RATE)
    filtered = lfilter(b, a, audio_np)
    max_val = np.max(np.abs(filtered))
    if max_val > 0: filtered = filtered / max_val
    return filtered.astype(np.float32)

# --- KINETIC ENGINE ---
class KineticMouse:
    def __init__(self):
        self.vx, self.vy = 0, 0
        pyautogui.PAUSE = 0
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            if abs(self.vx) > 0.1 or abs(self.vy) > 0.1:
                pyautogui.moveRel(int(self.vx), int(self.vy), _pause=False)
                self.vx *= FRICTION
                self.vy *= FRICTION
            time.sleep(1/60)

    def push(self, vowel):
        d = IMPULSE * 0.707
        mapping = {"A": (-d, -d), "E": (d, -d), "I": (d, d), "O": (-d, d), "U": (0, 0)}
        if vowel in mapping:
            if vowel == "U": self.vx, self.vy = 0, 0
            else: 
                dx, dy = mapping[vowel]
                self.vx += dx; self.vy += dy

# --- TRAINING ---
def train(stream):
    profiles = {}
    targets = ["A", "E", "I", "O", "U", "TONY"]
    notify("NoX Setup", "Starte Eichung der Vokale...")
    for t in targets:
        print(f"Bitte sprechen: {t}")
        while stream.get_read_available() > 0: stream.read(stream.get_read_available(), False)
        input(f"ENTER für Snapshot {t}...")
        frames = [stream.read(CHUNK, False) for _ in range(int(RATE/CHUNK * 1.2))]
        audio = np.frombuffer(b"".join(frames), dtype=np.int16).astype(np.float32) / 32768.0
        mfcc = np.mean(librosa.feature.mfcc(y=audio, sr=RATE, n_mfcc=13), axis=1)
        profiles[t] = mfcc
    with open(PROFILE_FILE, "wb") as f: pickle.dump(profiles, f)
    notify("NoX Setup", "Eichung abgeschlossen.")

# --- MAIN LOOP ---
def main():
    mouse = KineticMouse()
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)

    if not os.path.exists(PROFILE_FILE):
        train(stream)
    
    with open(PROFILE_FILE, "rb") as f:
        profiles = pickle.load(f)

    print(">>> NoX listen9 Online. Full Focus.")
    notify("NoX Status", "System Online")

    while True:
        try:
            data = stream.read(CHUNK, False)
            audio_int16 = np.frombuffer(data, dtype=np.int16)
            audio_np = audio_int16.astype(np.float32) / 32768.0
            
            # Fast Matching (MFCC)
            mfcc = np.mean(librosa.feature.mfcc(y=audio_np, sr=RATE, n_mfcc=13), axis=1)
            best_cmd, min_dist = None, 1.0
            for cmd, vec in profiles.items():
                dist = cosine(mfcc, vec)
                if dist < min_dist: min_dist, best_cmd = dist, cmd

            if min_dist < THRESHOLD_MATCH:
                if best_cmd == "TONY":
                    mouse.vx, mouse.vy = 0, 0
                    play_sound("bip")
                    notify("NoX Handshake", "HELO TONY - Höre zu...")
                    
                    frames = [stream.read(CHUNK, False) for _ in range(int(RATE/CHUNK * 4.0))]
                    audio_cmd = np.frombuffer(b"".join(frames), dtype=np.int16).astype(np.float32) / 32768.0
                    segments, _ = whisper.transcribe(audio_cmd, language="de", beam_size=1)
                    text = " ".join([s.text for s in segments]).lower()
                    
                    if "klick" in text: pyautogui.click()
                    elif "tapp" in text: pyautogui.hotkey('command', 'tab')
                    elif "tippen" in text: pyautogui.write(text.split("tippen")[-1].strip())
                    
                    play_sound("done")
                else:
                    mouse.push(best_cmd)

        except Exception: continue

if __name__ == "__main__":
    main()
