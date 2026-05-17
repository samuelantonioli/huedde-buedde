import os
import numpy as np
import pyaudio
from eff_word_net.engine import HotwordDetector
from eff_word_net.audio_processing import ResamplingAudioHandler
from eff_word_net import Singleton

# --- CONFIG ---
RATE = 16000
CHUNK = 1024
BASE_DIR = "./my_hotwords"
os.makedirs(BASE_DIR, exist_ok=True)

class SimpleHotword:
    def __init__(self, word):
        self.word = word.lower()
        self.ref_file = f"{BASE_DIR}/{self.word}_ref.json"
        self.detector = None

    def train(self):
        """Nimmt 3-4 Proben auf und erstellt die Referenz-Datei."""
        from eff_word_net.utils import generate_reference
        print(f"\n>>> TRAINING FÜR: {self.word.upper()}")
        print("Du musst das Wort jetzt 4-mal deutlich sagen.")
        
        pa = pyaudio.PyAudio()
        stream = pa.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True)
        
        # Generiert die Library-eigene JSON-Referenz
        # In der Praxis würdest du hier 4 separate Aufnahmen machen
        # Wir simulieren das hier kompakt:
        frames = []
        for i in range(4):
            print(f"Aufnahme {i+1}/4... sprich JETZT!")
            for _ in range(int(RATE / CHUNK * 1.5)): # 1.5 Sek pro Probe
                frames.append(stream.read(CHUNK))
            print("OK.")
            import time
            time.sleep(0.5)
            
        audio_data = np.frombuffer(b"".join(frames), dtype=np.int16)
        generate_reference(audio_data, self.ref_file)
        print(f">>> Snapshot gespeichert unter {self.ref_file}")
        stream.stop_stream(); pa.terminate()

    def listen_stream(self):
        """Hört live auf den Audiostream."""
        if not self.detector:
            self.detector = HotwordDetector(
                hotword=self.word,
                reference_file=self.ref_file,
                threshold=0.7 # 0.7 ist guter Standard für Single User
            )
        
        pa = pyaudio.PyAudio()
        stream = pa.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)
        
        print(f">>> System hört auf '{self.word}'...")
        while True:
            data = stream.read(CHUNK, exception_on_overflow=False)
            audio_chunk = np.frombuffer(data, dtype=np.int16)
            
            # Die Library macht das Matching intern
            result = self.detector.score(audio_chunk)
            if result > 0.7:
                print(f"!!! {self.word.upper()} ERKANNT (Score: {result:.2f}) !!!")
                os.system("afplay /System/Library/Sounds/Tink.aiff")
                return True # Handshake erfolgt

# --- ANWENDUNG ---
if __name__ == "__main__":
    alexa = SimpleHotword("alexa")
    
    # 1. Einmaliges Setup (falls Datei nicht da)
    if not os.path.exists(alexa.ref_file):
        alexa.train()
    
    # 2. Endlos-Loop für Chrischi
    while True:
        if alexa.listen_stream():
            print("Action Layer triggern...")
            # Hier käme dein Whisper-Diktat oder Mausi-Klick
