# PERFECT LOOP

HAVE A CONVERSATION WITH AI AND CONTROL
YOUR COMPUTER USING YOUR VOICE - MOUSE AND KEYBOARD.

# Setup

Install https://lmstudio.ai LM Studio.

```python3 -m venv env
brew install ffmpeg

curl -L https://ollama.com -o ollama
chmod +x ollama
./ollama serve

# if pyaudio says sth:
brew install portaudio

. env/bin/activate
pip install --upgrade pip
pip install torchaudio
pip install openwakeword faster-whisper pyaudio pyautogui ollama torch numpy

import openwakeword
openwakeword.utils.download_models()
```
