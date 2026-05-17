import os
import time
import torch
import numpy as np
import pyaudio
import pyautogui
import subprocess
import ollama
import collections
import openwakeword
from faster_whisper import WhisperModel

# --- KONFIGURATION (Low-Storage & High-Speed) ---
# Moondream (~800MB) ist perfekt für wenig Platz & UI-Labels
VISION_MODEL = "moondream" 
STRATEGY_MODEL = "llama3.2:1b" # Winziger Mitdenker (~1.3GB)
WHISPER_MODEL_SIZE = "tiny"    # Winzig & schnell (~150MB)

# Audio Setup
CHUNK = 1280
RATE = 16000
FORMAT = pyaudio.paInt16

# --- INITIALISIERUNG ---
print("Lade Modelle...")
whisper = WhisperModel(WHISPER_MODEL_SIZE, device="cpu", compute_type="int8")
oww_model = openwakeword.Model() # Standard Wake Word: "alexa" (einfach zu ändern)
vad_model, utils = torch.hub.load(repo_or_dir='snakers4/silero-vad', model='silero_vad')
(get_speech_timestamps, _, _, _, _) = utils

# Buffer, damit nach dem Wake Word nichts fehlt (Pre-Roll)
pre_roll_buffer = collections.deque(maxlen=20) 

# --- DECORATORS ---
def step(func):
    def wrapper(*args, **kwargs):
        print(f"-> [RUNNING] {func.__name__}")
        return func(*args, **kwargs)
    return wrapper

# --- STEPS ---

@step
def trigger_homerow():
    script = 'tell application "System Events" to keystroke " " using {command down, shift down}'
    subprocess.run(["osascript", "-e", script])
    time.sleep(0.4) 

@step
def capture_ui():
    path = "ui_state.png"
    subprocess.run(["screencapture", "-x", path])
    return path

@step
def transcribe(audio_chunks):
    audio_data = b"".join(audio_chunks)
    audio_np = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
    segments, _ = whisper.transcribe(audio_np, beam_size=1, language="de")
    return " ".join([s.text for s in segments])

@step
def get_strategic_thought(user_text):
    """Der Mitdenker prüft die Relevanz für Projekte."""
    # Platzhalter für deine Projekte/TODOs
    prompt = f"User will: {user_text}. Wie passt das zu 'Produktivität'? Antworte kurz."
    res = ollama.chat(model=STRATEGY_MODEL, messages=[{'role': 'user', 'content': prompt}])
    return res['message']['content']

@step
def get_ai_decision(user_text, image_path):
    prompt = f"""USER REQUEST: {user_text}
    Du siehst Homerow-Labels (Buchstaben). GIB NUR DAS FORMAT:
    - TYPE: [Buchstabe]
    - WRITE: [Text]
    - HOTKEY: [key1, key2]
    """
    res = ollama.chat(model=VISION_MODEL, messages=[{'role': 'user', 'content': prompt, 'images': [image_path]}])
    return res['message']['content'].strip()

@step
def execute_interaction(command):
    try:
        if "TYPE:" in command:
            key = command.split("TYPE:")[1].strip().lower()[0] # Nur 1. Buchstabe
            pyautogui.press(key)
        elif "WRITE:" in command:
            pyautogui.write(command.split("WRITE:")[1].strip())
        elif "HOTKEY:" in command:
            keys = [k.strip() for k in command.split("HOTKEY:")[1].split(",")]
            pyautogui.hotkey(*keys)
    except Exception as e:
        print(f"Fehler bei Ausführung: {e}")

# --- VOICE ENGINE ---

def listen_loop():
    p = pyaudio.PyAudio()
    stream = p.open(format=FORMAT, channels=1, rate=RATE, input=True, frames_per_buffer=CHUNK)
    print("\n[READY] Warte auf Wake Word 'Alexa'...")

    while True:
        data = stream.read(CHUNK, exception_on_overflow=False)
        pre_roll_buffer.append(data)
        
        # Wake Word Erkennung
        audio_int16 = np.frombuffer(data, dtype=np.int16)
        prediction = oww_model.predict(audio_int16)

        if any(v > 0.5 for v in prediction.values()):
            print("\n[!] Wake Word erkannt!")
            os.system("say 'Ja?'") # Sofortiges Feedback für Snappiness
            
            # Aufnahme bis Stille (VAD)
            recorded_chunks = list(pre_roll_buffer)
            silent_chunks = 0
            active = True
            
            while active:
                chunk_data = stream.read(CHUNK)
                recorded_chunks.append(chunk_data)
                
                # VAD Check
                v_chunk = np.frombuffer(chunk_data, dtype=np.int16)
                prob = vad_model(torch.from_numpy(v_chunk.astype(np.float32) / 32768.0), RATE).item()
                
                if prob < 0.3: silent_chunks += 1
                else: silent_chunks = 0
                
                if silent_chunks > 25: break # ca. 2 Sek Stille

            # Verarbeitungskette
            user_intent = transcribe(recorded_chunks)
            print(f"USER: {user_intent}")
            
            if user_intent.strip():
                # High Level Mitdenker (Auskommentiert für Speed, falls nötig)
                # thought = get_strategic_thought(user_intent)
                
                trigger_homerow()
                img = capture_ui()
                
                ai_cmd = get_ai_decision(user_intent, img)
                execute_interaction(ai_cmd)
                os.system("say 'Erledigt'")

if __name__ == "__main__":
    listen_loop()
