import os
import torch
import numpy as np
import pyaudio
import collections
import openwakeword
import time
from faster_whisper import WhisperModel

# --- CONFIG ---
#WHISPER_MODEL = "distil-medium.en"
WHISPER_MODEL = "distil-large-v3"
RATE = 16000
CHUNK = 512 
THRESHOLD = 0.7  # Wake-word Empfindlichkeit

# --- INIT ---
print("Initialisiere Ohren...")
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=4)
# WICHTIG: Falls onnx-Dateien fehlen, Pfad manuell setzen oder curl-Befehl von oben nutzen
oww_model = openwakeword.Model(inference_framework="onnx")

vad_model, utils = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')
(get_speech_timestamps, _, _, _, _) = utils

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
        try:
            data = stream.read(CHUNK, exception_on_overflow=False)
            pre_roll.append(data)
            
            audio_int16 = np.frombuffer(data, dtype=np.int16)
            prediction = oww_model.predict(audio_int16)

            if any(v > THRESHOLD for v in prediction.values()):
                print("\n[!] Wake-Word erkannt!")
                # Kurzer Sound statt langem 'say' reduziert Echo-Gefahr
                os.system("afplay /System/Library/Sounds/Tink.aiff &") 
                
                # Cleanup für neuen Start
                recorded_chunks = [] 
                pre_roll.clear() 
                oww_model.reset() # Internen Zustand der Erkennung nullen
                
                # Warte kurz auf Sound-Ende und leere den Puffer
                time.sleep(0.3)
                while stream.get_read_available() > 0:
                    stream.read(stream.get_read_available(), exception_on_overflow=False)

                silent_chunks = 0
                is_speaking = False
                
                print("Höre zu...")
                while True:
                    chunk = stream.read(CHUNK, exception_on_overflow=False)
                    recorded_chunks.append(chunk)
                    
                    v_audio = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768.0
                    speech_prob = vad_model(torch.from_numpy(v_audio), RATE).item()
                    
                    if speech_prob > 0.4:
                        is_speaking = True
                        silent_chunks = 0
                    else:
                        silent_chunks += 1
                    
                    # Stoppe nach ca. 1.2s Stille
                    if (is_speaking and silent_chunks > 35) or (not is_speaking and silent_chunks > 70): 
                        break
                
                if is_speaking:
                    text = transcribe(recorded_chunks)
                    print(f"DU: {text}")
                    
                    if "ende" in text.lower():
                        os.system("say 'Bis später' &")
                        break
                    
                    # Feedback-Sound und Puffer-Reinigung
                    os.system("afplay /System/Library/Sounds/Glass.aiff &")
                    time.sleep(0.8)
                    while stream.get_read_available() > 0:
                        stream.read(stream.get_read_available(), exception_on_overflow=False)
                    
                    oww_model.reset()
                    print("\n>>> Wieder bereit...")
                else:
                    print(">>> Fehlalarm.")
                    oww_model.reset()

        except OSError:
            # Ignoriere kurzzeitige Overflows
            continue

if __name__ == "__main__":
    try:
        main_conversation_loop()
    except KeyboardInterrupt:
        print("\nBeendet.")
