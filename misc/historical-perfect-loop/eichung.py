import sounddevice as sd
import numpy as np
import librosa
import pickle
import os

RATE = 16000
DURATION = 1.2
# WICHTIG: Diese Wörter genau so einsprechen!
COMMANDS = ["nordwest", "nordost", "südwest", "südost", "klick", "tippen", "stopp"]

def eichen():
    profile = {}
    print("--- NuclearOS Eichung ---")
    for cmd in COMMANDS:
        print(f"\nSprich: [{cmd.upper()}]")
        input("ENTER zum Start...")
        rec = sd.rec(int(DURATION * RATE), samplerate=RATE, channels=1)
        sd.wait()
        audio = rec.flatten()
        mfcc = np.mean(librosa.feature.mfcc(y=audio, sr=RATE, n_mfcc=13), axis=1)
        profile[cmd] = mfcc
    with open("voice_profile.pkl", "wb") as f:
        pickle.dump(profile, f)
    print("\nProfil 'voice_profile.pkl' erstellt!")

if __name__ == "__main__":
    eichen()
