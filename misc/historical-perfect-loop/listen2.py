import os
import torch
import numpy as np
import pyaudio
import collections
import openwakeword
import time
from faster_whisper import WhisperModel

# --- CONFIG ---
WHISPER_MODEL = "distil-medium.en"
RATE = 16000
CHUNK = 512 # Silero-nativ

# --- INIT ---
print("Initialisiere Ohren...")
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
oww_model = openwakeword.Model(inference_framework="onnx")

vad_model, utils = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')
(get_speech_timestamps, _, _, _, _) = utils

# Buffer für 1.5s Pre-Roll
pre_roll = collections.deque(maxlen=int(RATE / CHUNK * 1.5)) 

def transcribe(audio_chunks):
    audio_data = b"".join(audio_chunks)
    audio_np = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
    segments, _ = whisper.transcribe(audio_np, beam_size=1)
    return " ".join([s.text for s in segments])

def main_conversation_loop():
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)
    
    print("\n>>> System bereit. Sag 'Alexa'...")

    while True:
        data = stream.read(CHUNK, exception_on_overflow=False)
        pre_roll.append(data)
        
        audio_int16 = np.frombuffer(data, dtype=np.int16)
        prediction = oww_model.predict(audio_int16)

        # Höherer Threshold gegen Fehlalarme
        if any(v > 0.7 for v in prediction.values()):
            print("\n[!] Wake-Word erkannt!")
            os.system("say 'hm?' &") 
            
            # WICHTIG: Buffer für das Wake-Word löschen, damit es nicht in die Transkription rutscht
            # und keine Endlosschleife triggert
            recorded_chunks = [] 
            pre_roll.clear() 
            
            # Kurz warten bis 'say' fertig ist und Müll im Stream löschen
            time.sleep(0.3)
            stream.read(stream.get_read_available(), exception_on_overflow=False)

            silent_chunks = 0
            is_speaking = False
            max_silence = 40 # ca. 1.3s Geduld für Pausen
            
            print("Höre zu...")
            
            # Dynamische Aufnahme
            while True:
                chunk = stream.read(CHUNK, exception_on_overflow=False)
                recorded_chunks.append(chunk)
                
                v_audio = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768.0
                speech_prob = vad_model(torch.from_numpy(v_audio), RATE).item()
                
                if speech_prob > 0.4:
                    if not is_speaking: print("...Sprache erkannt")
                    is_speaking = True
                    silent_chunks = 0
                else:
                    silent_chunks += 1
                
                # Abbruch wenn fertig gesprochen oder nach 4s Stille ohne Wort
                if (is_speaking and silent_chunks > max_silence) or (not is_speaking and silent_chunks > 80): 
                    break
            
            if is_speaking:
                text = transcribe(recorded_chunks)
                print(f"DU: {text}")
                
                if "ende" in text.lower():
                    os.system("say 'Bis später'")
                    break
                
                os.system(f"say 'Verstanden.'")
                # Nach 'say' kurz warten und Puffer putzen
                time.sleep(0.6)
                stream.read(stream.get_read_available(), exception_on_overflow=False)
            else:
                print(">>> Fehlalarm (Hintergrundgeräusch)")

if __name__ == "__main__":
    main_conversation_loop()
