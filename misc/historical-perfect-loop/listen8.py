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
from faster_whisper import WhisperModel
from scipy.spatial.distance import cosine
from scipy.signal import butter, lfilter

# --- CONFIG ---
RATE = 16000
CHUNK = 1024
VOWELS = ["A", "E", "I", "O", "U"]
PROFILE_FILE = "vowel_profiles.pkl"
THRESHOLD_MATCH = 0.15 # Je niedriger, desto präziser
FRICTION = 0.92
IMPULSE = 50

# --- AUDIO TOOLS ---
def butter_bandpass(lowcut, highcut, fs, order=5):
    nyq = 0.5 * fs
    return butter(order, [lowcut / nyq, highcut / nyq], btype='band')

def audio_prefilter(audio_np):
    b, a = butter_bandpass(300, 4000, RATE)
    filtered = lfilter(b, a, audio_np)
    max_val = np.max(np.abs(filtered))
    if max_val > 0: filtered = filtered / max_val
    return filtered.astype(np.float32)

# --- TRAINING FUNKTION ---

def train():
    """Erstellt akustische Snapshots deiner Vokale."""
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)
    profiles = {}

    print("\n=== START TRAINING (EICHUNG) ===")
    
    # Kurz warten, damit sich der Stream stabilisiert
    time.sleep(1) 

    for v in VOWELS:
        print(f"\nSprich ein langes: >>> {v} <<<")
        input("Drücke ENTER zum Starten der Aufnahme (1.5 Sek)...")
        
        # WICHTIG: Puffer leeren, damit kein alter Müll den Overflow erzeugt
        while stream.get_read_available() > 0:
            stream.read(stream.get_read_available(), exception_on_overflow=False)

        frames = []
        # Wir lesen in kleinen Häppchen und ignorieren Overflows
        for _ in range(0, int(RATE / CHUNK * 1.5)):
            data = stream.read(CHUNK, exception_on_overflow=False) # <--- FIX HIER
            frames.append(data)
        
        audio_np = np.frombuffer(b"".join(frames), dtype=np.int16).astype(np.float32) / 32768.0
        audio_f = audio_prefilter(audio_np)
        
        mfcc = np.mean(librosa.feature.mfcc(y=audio_f, sr=RATE, n_mfcc=13), axis=1)
        profiles[v] = mfcc
        print(f"Snapshot für {v} gespeichert.")

    with open(PROFILE_FILE, "wb") as f:
        pickle.dump(profiles, f)
    
    stream.stop_stream()
    stream.close()
    p.terminate() # Pyaudio ordentlich beenden
    print("\nTraining beendet. Profile gesichert.")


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
                self.vx *= FRICTION; self.vy *= FRICTION
            time.sleep(1/60)

    def push(self, vowel):
        # Mapping der Vokale auf Richtungen (NoX/Mizo Style)
        d = IMPULSE * 0.707
        if vowel == "A": self.vx -= d; self.vy -= d # Nordwest
        if vowel == "E": self.vx += d; self.vy -= d # Nordost
        if vowel == "I": self.vx += d; self.vy += d # Südost
        if vowel == "O": self.vx -= d; self.vy += d # Südwest
        if vowel == "U": self.vx, self.vy = 0, 0    # STOPP

# --- MAIN ENGINE ---
def main():
    if not os.path.exists(PROFILE_FILE):
        train()

    with open(PROFILE_FILE, "rb") as f:
        PROFILES = pickle.load(f)

    print("Initialisiere Whisper (Backup)...")
    whisper = WhisperModel("distil-large-v3", device="cpu", compute_type="int8", cpu_threads=8)
    mouse = KineticMouse()
    
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)
    
    print("\n>>> NoX Online. Navigiere mit Vokalen (A,E,I,O). U zum Stoppen.")

    while True:
        try:
            data = stream.read(CHUNK, exception_on_overflow=False)
            audio_np = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
            
            # 1. FAST MATCH (Vektoren)
            mfcc = np.mean(librosa.feature.mfcc(y=audio_np, sr=RATE, n_mfcc=13), axis=1)
            
            best_v = None
            min_dist = 1.0
            for v, vec in PROFILES.items():
                dist = cosine(mfcc, vec)
                if dist < min_dist:
                    min_dist, best_v = dist, v

            if min_dist < THRESHOLD_MATCH:
                print(f"Vokal erkannt: {best_v} ({min_dist:.2f})")
                mouse.push(best_v)
            
            # Hier könnte parallel Whisper für Sprache laufen (wie in listen6)

        except KeyboardInterrupt:
            break

if __name__ == "__main__":
    # Falls du neu trainieren willst, lösche vowel_profiles.pkl
    main()
