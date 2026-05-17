import os
import torch
import numpy as np
import pyaudio
import collections
import openwakeword
import time
from faster_whisper import WhisperModel

# --- CONFIG ---
WHISPER_MODEL = "distil-medium.en" # Schnell & präzise
RATE = 16000
CHUNK = 512 # Silero arbeitet optimal mit 512, 1024 oder 1536
# CHUNK = 1280 # Optimale Größe für OpenWakeWord & VAD

# --- INIT ---
print("Initialisiere Ohren...")
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
oww_model = openwakeword.Model(inference_framework="onnx") # Nutzt standardmäßig "Alexa" oder "Jarvis"

# Silero VAD für präzise Pausenerkennung
vad_model, utils = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')
(get_speech_timestamps, _, _, _, _) = utils

# Speicher für die letzten 1.5 Sekunden (Pre-Roll)
pre_roll = collections.deque(maxlen=20) 

def transcribe(audio_chunks):
    audio_data = b"".join(audio_chunks)
    audio_np = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
    segments, _ = whisper.transcribe(audio_np, beam_size=1) # beam_size 1 = Max Speed
    return " ".join([s.text for s in segments])

def main_conversation_loop():
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)
    
    print("\n>>> System bereit. Sag das Wake-Word...")

    while True:
        data = stream.read(CHUNK, exception_on_overflow=False)
        pre_roll.append(data)
        
        # 1. Wake-Word Check
        audio_int16 = np.frombuffer(data, dtype=np.int16)
        prediction = oww_model.predict(audio_int16)

        if any(v > 0.8 for v in prediction.values()):
            print("\n[!] Aktiv! Ich höre...")
            os.system("say 'hm?' &") # Kurzes lokales Feedback
            # Kurz warten und den angestauten Puffer "weglesen"
            time.sleep(0.1)
            stream.read(stream.get_read_available(), exception_on_overflow=False)

            recorded_chunks = list(pre_roll)
            silent_chunks = 0
            is_speaking = False
            
            # 2. Dynamische Aufnahme (VAD)
            while True:
                chunk = stream.read(CHUNK)
                recorded_chunks.append(chunk)
                
                # VAD Check
                v_audio = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768.0
                speech_prob = vad_model(torch.from_numpy(v_audio), RATE).item()
                
                if speech_prob > 0.4:
                    is_speaking = True
                    silent_chunks = 0
                elif is_speaking:
                    silent_chunks += 1
                
                # Dynamische Pause: Erhöhe 25 (ca 2s) für "komplexe Gedanken"
                if is_speaking and silent_chunks > 30: 
                    break
            
            # 3. Sofort-Transkription
            text = transcribe(recorded_chunks)
            print(f"DU: {text}")
            
            # Hier kannst du deine Logik einbauen
            if "ende" in text.lower():
                os.system("say 'Bis später'")
                break
                
            # Kurzes Feedback, um Zeit für das VLM (später) zu überbrücken
            os.system(f"say 'Verstanden.'")

if __name__ == "__main__":
    main_conversation_loop()
