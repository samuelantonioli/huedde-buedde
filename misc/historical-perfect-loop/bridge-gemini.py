#!/usr/bin/env python3

import hashlib
import json
import subprocess
import time
import sys
from prompt_toolkit import prompt
from prompt_toolkit.key_binding import KeyBindings


"""
    # Bindung: Normales Enter fügt eine neue Zeile ein
    @kb.add('c-m')  # 'c-m' ist das Signal für die Enter-Taste
    def xx(event):
        event.current_buffer.insert_text('\n')

    # Bindung: Alt + Enter schickt die Nachricht ab
    @kb.add('escape', 'enter')
    @kb.add('c-j')
    def xy(event):
        event.current_buffer.validate_and_handle()
"""

def get_input():
    """
    Erlaubt mehrzeilige Eingabe (Copy-Paste sicher).
    - ENTER: Neue Zeile
    - ALT + ENTER: Eingabe bestätigen/abschicken
    """
    kb = KeyBindings()

    # ENTER: Insert a new line
    @kb.add('c-m')
    def _(event):
        event.current_buffer.insert_text('\n')

    # ALT+ENTER (Standard)
    @kb.add('escape', 'enter')
    def _(event):
        event.current_buffer.validate_and_handle()

    try:
        # multiline=True aktiviert den Buffer für lange Blöcke
        text = prompt('IPI-Input (Alt+Enter zum Senden):\n> ', 
                      key_bindings=kb, 
                      multiline=False)
        text = text.strip()
        print("TEXT", text)
        return text
    except KeyboardInterrupt:
        print("wtf")
        return None


def chrome_js(js: str) -> str:
    return subprocess.check_output(
        ["chrome-cli", "execute", js],
        text=True
    ).strip()

chrome_js("alert('connected')")

def get_last_response():
    # JavaScript to find the last container and check for the footer text
    js_check = """
    (function() {
        const containers = document.querySelectorAll('[data-streaming-container]');
        const last = containers[containers.length - 1];
        if (last && last.innerText.includes('KI-Antworten können Fehler enthalten.')) {
            return last.innerText;
        }
        return "STILL_STREAMING";
    })()
    """
    
    while True:
        try:
            # Execute via chrome-cli
            result = subprocess.check_output(['chrome-cli', 'execute', js_check], text=True).strip()
            
            if result != "STILL_STREAMING" and result != "":
                print("Stream Complete.")
                return result
            
            print("Waiting for response to finish...")
            time.sleep(1)  # Polling interval
            
        except subprocess.CalledProcessError as e:
            print(f"Error calling chrome-cli: {e}")
            break

# Run the poller
final_text = get_last_response()


def chsend(msg: str):
    msg_json = json.dumps(msg)

    js = f"""
(function() {{
  const ta = document.querySelector("textarea[autocapitalize]");

  if (!ta) {{
    return "NO_TEXTAREA";
  }}

  ta.focus();

  ta.value = {msg_json};

  ta.dispatchEvent(new Event("input", {{
    bubbles: true
  }}));

  ta.dispatchEvent(new KeyboardEvent("keydown", {{
    key: "Enter",
    code: "Enter",
    keyCode: 13,
    which: 13,
    bubbles: true
  }}));

  return "SENT";
}})();
"""
    chrome_js(js)
    time.sleep(4.5)
    get_last_response()


def chread():
    js = r'''
(function() {
  const msgs = Array.from(
    document.querySelectorAll(
      '[data-container-id="main-col"]'
    )
  );

  if (!msgs.length) return "";

  return msgs[msgs.length - 1]
    .innerText
    .trim();
})();
'''
    FIXED_STRING = "KI-Antworten können Fehler enthalten. Weitere Informationen"
    CODE_IS_DANGEROUS = "Verwende Code mit Vorsicht."
    return chrome_js(js).replace(FIXED_STRING, "").replace(CODE_IS_DANGEROUS, "")


def local_llm(prompt: str) -> str:
    """
    Replace this with:
    - Ollama
    - Claude Code
    - OpenAI-compatible local server
    """

    result = subprocess.check_output(
        ["ollama", "run", "qwen3", prompt],
        text=True
    )

    return result.strip()


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def main():
    last_hash = ""

    while True:
        try:
            text = chread()

            if not text:
                time.sleep(2)
                continue

            h = sha(text)

            if h != last_hash:
                print("\n--- NEW MESSAGE ---\n")
                print(text)

                #print("I:")
                reply = get_input()
                #reply = sys.stdin.read()

                print("\n--- REPLY ---\n")
                print("reply", reply)

                chsend(reply)

                last_hash = h

            time.sleep(2)

        except KeyboardInterrupt:
            break

        except Exception as e:
            print("ERROR:", e)
            time.sleep(5)


if __name__ == "__main__":
    main()