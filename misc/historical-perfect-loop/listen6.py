import os
import torch
import numpy as np
import pyaudio
import librosa
import pickle
import pyautogui
import time
import threading
import tkinter as tk
from faster_whisper import WhisperModel
from scipy.spatial.distance import cosine
from scipy.signal import butter, lfilter

# --- CONFIG ---
RATE = 16000
CHUNK = 1024
THRESHOLD_MATCH = 0.15
FRICTION = 0.90  # GSAP Damping
IMPULSE = 40     # Power pro Wort

# --- INIT MODELS ---
print("Lade M2 Pro Engines...")
whisper = WhisperModel("distil-large-v3", device="cpu", compute_type="int8", cpu_threads=8)
with open("voice_profile.pkl", "rb") as f:
    PROFILES = pickle.load(f)

# --- KINETIC ENGINE ---
class KineticMouse:
    def __init__(self):
        self.vx, self.vy = 0, 0
        pyautogui.PAUSE = 0
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            if abs(self.vx) > 0.1 or abs(self.vy) > 0.1:
                pyautogui.moveRel(int(self.vx), int(self.vy))
                self.vx *= FRICTION
                self.vy *= FRICTION
            time.sleep(1/60)

    def push(self, cmd):
        d = IMPULSE * 0.707
        if cmd == "nordwest": self.vx -= d; self.vy -= d
        if cmd == "nordost":  self.vx += d; self.vy -= d
        if cmd == "südwest":  self.vx -= d; self.vy += d
        if cmd == "südost":   self.vx += d; self.vy += d
        if cmd == "stopp":    self.vx, self.vy = 0, 0
        if cmd == "klick":    pyautogui.click()
        if cmd == "tippen":   pyautogui.press('enter')

# --- HUD ---
class HUD:
    def __init__(self):
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True, "-alpha", 0.7)
        self.root.geometry("250x60+20+20")
        self.label = tk.Label(self.root, text="NoX READY", font=("Courier", 20), fg="green", bg="black")
        self.label.pack(expand=True, fill="both")
        threading.Thread(target=self.root.mainloop, daemon=True).start()

    def log(self, txt):
        self.label.config(text=txt.upper(), fg="magenta")
        threading.Timer(0.8, lambda: self.label.config(text="NoX READY", fg="green")).start()

# --- PROCESSING ---
def audio_prefilter(audio_np):
    nyq = 0.5 * RATE
    b, a = butter(5, [300/nyq, 4000/nyq], btype='band')
    return lfilter(b, a, audio_np).astype(np.float32)

def main():
    mouse = KineticMouse()
    hud = HUD()
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)

    print(">>> SYSTEM ONLINE. Navigiere mit Diagonale-Impulsen.")

    while True:
        data = stream.read(CHUNK, exception_on_overflow=False)
        audio_np = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
        
        # Fast Matching (MFCC)
        mfcc = np.mean(librosa.feature.mfcc(y=audio_np, sr=RATE, n_mfcc=13), axis=1)
        
        best_cmd = None
        min_dist = float('inf')
        for cmd, vec in PROFILES.items():
            dist = cosine(mfcc, vec)
            if dist < min_dist:
                min_dist, best_cmd = dist, cmd

        if min_dist < THRESHOLD_MATCH:
            hud.log(best_cmd)
            mouse.push(best_cmd)

if __name__ == "__main__":
    main()
