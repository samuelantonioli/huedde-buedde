import os

import torch
import numpy as np
import pyaudio
import collections
import openwakeword
import time
import threading
import subprocess
import pyautogui
import pyperclip
from faster_whisper import WhisperModel
import numpy as np
from scipy.signal import butter, lfilter

def butter_bandpass(lowcut, highcut, fs, order=5):
    nyq = 0.5 * fs
    low = lowcut / nyq
    high = highcut / nyq
    b, a = butter(order, [low, high], btype='band')
    return b, a

def audio_prefilter(audio_np, fs=16000):
    # 1. Bandpass Filter (300Hz bis 4000Hz ist ideal für Sprache)
    b, a = butter_bandpass(300, 4000, fs, order=5)
    filtered_audio = lfilter(b, a, audio_np)
    
    # 2. Normalisierung (Lautstärke auf Max ziehen)
    max_val = np.max(np.abs(filtered_audio))
    if max_val > 0:
        filtered_audio = filtered_audio / max_val
        
    return filtered_audio.astype(np.float32)

# --- CONFIG ---
# Distil-Large-v3 ist super, braucht aber beim 1. Mal Laden Platz & Zeit.
#WHISPER_MODEL = "distil-large-v3" 
WHISPER_MODEL = "distil-medium.en"
RATE = 16000
CHUNK = 512 
THRESHOLD = 0.7  

# --- INIT ---
print("Initialisiere High-Speed Ohren...")
# M2 Pro hat 10-12 Kerne, wir geben Whisper 8 für maximale Power
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=8)
oww_model = openwakeword.Model(inference_framework="onnx")


# Silero VAD (lokal)
vad_model, utils = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')
(get_speech_timestamps, _, _, _, _) = utils

pre_roll = collections.deque(maxlen=int(RATE / CHUNK * 1.5)) 

pyautogui.FAILSAFE = True

def workwith(text, spelling=False):
    # 1. Säuberung: Alles klein, Leerzeichen weg
    # "  L S" -> "ls"
    clean_keys = text
    if spelling:
        clean_keys = text.lower().replace(" ", "").strip()
    
        if not clean_keys:
            return

    print(f"Drücke Tasten: {list(clean_keys)}")

    # 2. Kurze Pause vor dem Tippen, damit das System bereit ist
    time.sleep(0.1)

    # 3. Nacheinander pressen
    for char in clean_keys:
        # Wir nutzen press() für einzelne Tasten
        pyautogui.press(char)
        # Kleiner Delay zwischen den Tasten (optional, macht es stabiler)
        time.sleep(0.05)

    # Optional: Ein kleiner Sound als Bestätigung
    #os.system("afplay /System/Library/Sounds/Submarine.aiff &")

def workwith(text, spelling=False):
    # 1. Säuberung
    clean_text = text.strip()
    
    #if spelling:
    #    # Falls es Buchstabieren sein soll: Leerzeichen weg, kleingeschrieben
    #    clean_text = clean_text.lower().replace(" ", "")
    
    if not clean_text:
        return

    print(f"Kopiere und füge ein: {clean_text}")

    # 2. In die Zwischenablage kopieren
    pyperclip.copy(clean_text)

    # 3. Kurze Pause, damit das Clipboard-System Zeit hat
    time.sleep(0.19)

    # 4. Einfügen (Cmd+V für Mac, da du osascript/afplay nutzt)
    # Wenn du auf Windows/Linux bist, ändere 'command' zu 'ctrl'
    pyautogui.hotkey('command', 'v')

    # Optional: Enter drücken, falls der Text direkt abgeschickt werden soll
    # pyautogui.press('enter')

def activate_homerow():
    """Triggert Homerow im Hintergrund."""
    def run_script():
        # Der AppleScript Aufruf für Cmd+Shift+Space
        script = 'tell application "System Events" to keystroke " " using {shift down, command down}'
        subprocess.run(["osascript", "-e", script])
    
    # Startet den Prozess in einem eigenen Thread, damit der Loop sofort weiterläuft
    threading.Thread(target=run_script, daemon=True).start()


"""
def transcribe(audio_chunks):
    audio_data = b"".join(audio_chunks)
    audio_np = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
    # Beam_size 1 ist ENTSCHEIDEND für Snappiness (kein langes Abwägen)
    segments, _ = whisper.transcribe(audio_np, beam_size=1, language="en")
    return " ".join([s.text for s in segments])
"""

def transcribe(audio_chunks, spelling=False):
    audio_data = b"".join(audio_chunks)
    audio_np = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
    
    # --- NEU: VORFILTER ANWENDEN ---
    audio_np = audio_prefilter(audio_np, RATE)
    
    # Danach wie gewohnt Whisper aufrufen...
    segments, _ = whisper.transcribe(audio_np, beam_size=1, language="en")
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

            active_word = None
            for word, score in prediction.items():
                if score > THRESHOLD:
                    active_word = word
                    break

            if active_word: # any(v > THRESHOLD for v in prediction.values()):
                print(f"\n[!] Wake-Word erkannt! {active_word}")
                clicking = "alexa" in active_word
                if clicking:
                    activate_homerow()
                os.system("afplay /System/Library/Sounds/Tink.aiff &") 
                
                recorded_chunks = [] 
                pre_roll.clear() 
                oww_model.reset()
                
                # Schneller Flush (0.1s statt 0.3s)
                time.sleep(0.1)
                while stream.get_read_available() > 0:
                    stream.read(stream.get_read_available(), exception_on_overflow=False)

                silent_chunks = 0
                is_speaking = False
                
                # SNAPPY VAD: 
                # 15 Chunks bei 512 Samples = ~0.48 Sekunden Stille bis zum Cut.
                #MAX_SILENCE_CHUNKS = 15 
                MAX_SILENCE_CHUNKS = 45

                print("Höre zu...")
                while True:
                    chunk = stream.read(CHUNK, exception_on_overflow=False)
                    recorded_chunks.append(chunk)
                    
                    v_audio = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768.0
                    speech_prob = vad_model(torch.from_numpy(v_audio), RATE).item()
                    
                    if speech_prob > 0.5: # Etwas höhere Schwelle gegen Rauschen
                        is_speaking = True
                        silent_chunks = 0
                    elif is_speaking:
                        silent_chunks += 1
                    
                    # Wenn gesprochen wurde: Sofortiger Cut nach 0.5s Stille
                    if is_speaking and silent_chunks > MAX_SILENCE_CHUNKS: 
                        break
                    
                    # Falls gar nichts gesagt wird: Abbruch nach 3s
                    if not is_speaking and len(recorded_chunks) > 90:
                        break
                
                if is_speaking:
                    print("Transkribiere...") # Sollte jetzt fast instant kommen
                    start_time = time.time()
                    text = transcribe(recorded_chunks, clicking)
                    duration = time.time() - start_time
                    print(f"DU ({duration:.2f}s): {text}")
                    workwith(text) #, clicking)
                    
                    if "ende" in text.lower() or "beenden" in text.lower():
                        os.system("say 'Bis bald' &")
                        break
                    
                    os.system("afplay /System/Library/Sounds/Glass.aiff &")
                    # Kurzer Cooldown
                    time.sleep(0.4)
                    while stream.get_read_available() > 0:
                        stream.read(stream.get_read_available(), exception_on_overflow=False)
                    
                    oww_model.reset()
                    print("\n>>> Wieder bereit...")
                else:
                    print(">>> Fehlalarm.")
                    oww_model.reset()

        except OSError:
            continue

if __name__ == "__main__":
    try:
        main_conversation_loop()
    except KeyboardInterrupt:
        print("\nBeendet.")
