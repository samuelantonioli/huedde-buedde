# DEPENDS ON TOOL homerow @ macOS
import time
import base64

import requests
import pyautogui
import pygetwindow

# mac specific
import Quartz
from AppKit import NSWorkspace
from Quartz import CGWindowListCopyWindowInfo, kCGNullWindowID, kCGWindowListOptionOnScreenOnly, kCGWindowListExcludeDesktopElements

def list_windows():
    window_list = []
    options = kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements
    window_info_list = CGWindowListCopyWindowInfo(options, kCGNullWindowID)
    for window_info in window_info_list:
        window_list.append({
            "window_id": window_info.get("kCGWindowNumber"),
            "window_name": window_info.get("kCGWindowName", "Unknown"),
            "owner_name": window_info.get("kCGWindowOwnerName")
        })
    return window_list

def focus(window_id):
    script = f'''
    tell application "System Events"
        set frontmost of the first process whose windows contains (every window whose id is {window_id}) to true
    end tell
    '''
    from AppKit import NSAppleScript
    NSAppleScript.alloc().initWithSource_(script).executeAndReturnError_(None)




# OpenAI API Key
# api_key = "YOUR_OPENAI_API_KEY"
api_key = "sk-yyy"
headers = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {api_key}"
}

"""
Was mache ich eigentlich?

- Ich navigiere im Internet
- Ich schreibe Dinge/Code in Textdateien
- Ich führe Dinge aus

Neuer Tab (new_tab)
Neues Fenster (new_window)
"""

prompt = """You are an AI assistant that helps to navigate a computer.

DO THIS TASK: "{task}"

DO IT RIGHT. HAVE THE MINDSET OF SOMEONE WHO DOES IT RIGHT AND GIVES SOLUTIONS.

You output Python code to control a computer.
If you want to say something, use python comments.
Don't output markdown code, just pure raw python code that is directly ready for execution.

You get the following:
- A screenshot of the current screen with LETTERS-TO-SELECT-ACTIONS shortcuts to select elements.
-- You can ONLY use python pynput library code to trigger them.
-- If you are at the write window already (e.g. you want to write text where the cursor currently is), do a pyautogui.press('escape') and a time.sleep(0.25) before writing.
- A task to execute on it.

Examples of python pynput usage:
>>> dir(pynput.keyboard.Key)
[..., 'alt', 'alt_r', 'backspace', 'caps_lock', 'cmd', 'cmd_r', 'ctrl', 'ctrl_r', 'delete', 'down', 'end', 'enter', 'esc', 'f1', 'f10', 'f11', 'f12', 'f13', 'f14', 'f15', 'f16', 'f17', 'f18', 'f19', 'f2', 'f20', 'f3', 'f4', 'f5', 'f6', 'f7', 'f8', 'f9', 'home', 'left', 'media_next', 'media_play_pause', 'media_previous', 'media_volume_down', 'media_volume_mute', 'media_volume_up', 'page_down', 'page_up', 'right', 'shift', 'shift_r', 'space', 'tab', 'up']
```python
from pynput.keyboard import Key, Controller
keyboard = Controller()
# Press and release space
keyboard.press(Key.space)
keyboard.release(Key.space)
# Type a lower case A; this will work even if no key on the
# physical keyboard is labelled 'A' 
keyboard.press('a')
keyboard.release('a')
# Type two upper case As
keyboard.press('A')
keyboard.release('A')
with keyboard.pressed(Key.shift):
    keyboard.press('a')
    keyboard.release('a')
# Type 'Hello World' using the shortcut type method
keyboard.type('Hello World')
```

DO THIS TASK: "{task}"

Please also be aware: You can create a new tab for a new file in Sublime Text with Cmd+n. Use Cmd+t in Brave to make a new tab and Cmd+Shift+n for a new window because I prefer incognito tabs.

Do the task in the most efficient way. If you look for something on a page, don't forget you can scroll with PAGE UP and PAGE DOWN.

OUTPUT THE CODE IN A WAY THAT CAN BE EXECUTED DIRECTLY, NO SAMPLE CODE AND NO "change this if needed" - THIS RUNS DIRECTLY!

Big letter instructions are very important, follow them!

DONT USE placeholder instructions!
Switch to windows using the LETTERS YOU SEE ON THE SCREENSHOT WITH pynput.write INSTRUCTIONS ONLY (LOOK AT THE BOXES IN THE SCREENSHOT), DONT TRY TO USE Alt/Tab or other methods!
It's keyboard.type('DS') for example.
MAKE SURE YOU USE THE CORRECT LETTERS YOU GET FROM THE YELLOW BOXES ON THE SCREENSHOT.

IMPORTANT: ONLY USE pynput and time.sleep to accomplish your goals!

YOU NEED TO USE THE RIGHT LETTERS FROM THE YELLOW BOXES! YOU MISTAKE THEM OR GIVE ME WRONG LETTERS OFTEN, PLEASE BE CAREFUL.

DO A THINKING PROCESS AND ASK YOURSELF: WHICH YELLOW BOX IS IMPORTANT TO ACHIEVE THE TASK AND WHAT LETTERS DO I NEED TO TYPE, IF AT ALL.
DONT ASSUME THE RIGHT LETTERS, FIND THEM IN THE SCREENSHOT PROVIDED.

DO THE WHOLE TASK!

DONT TRY TO CLOSE POPUPS ETC, ONLY GIVE ONE keyboard.type COMMAND FOR NAVIGATION IF YOU GIVE ONE.

DO THIS TASK: "{task}"

"""

def encode_image(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')

def init_vim_controls():
    time.sleep(1)
    pyautogui.hotkey('shift', 'command', 'space')
    pyautogui.press('escape')
    time.sleep(0.5)
    pyautogui.hotkey('shift', 'command', 'space')
    time.sleep(1)
    pyautogui.press('escape')

def trigger_vim_controls():
    pyautogui.hotkey('shift', 'command', 'space')

def save_screenshot():
    im = pyautogui.screenshot()
    im.save("screenshot.png")

def send_prompt(task):
    trigger_vim_controls()
    save_screenshot()
    base64_image = encode_image("screenshot.png")
    # send prompt
    active_window = pygetwindow.getActiveWindow()
    # all_windows = pygetwindow.getAllTitles()
    all_windows = '\n'.join(['- ID={} (App "{}") "{}"'.format(x['window_id'], x['owner_name'], x['window_name']) for x in list_windows()])
    payload = {
        "model": "gpt-4-vision-preview",
        "messages": [
          {
            "role": "user",
            "content": [
              {
                "type": "text",
                # "text": prompt.format(active_window, all_windows, task),
                "text": prompt.format(task=task),
              },
              {
                "type": "image_url",
                "image_url": {
                  "url": f"data:image/jpeg;base64,{base64_image}"
                }
              },
              # {
              #   "type": "image_url",
              #   "image_url": {
              #     "url": f"data:image/jpeg;base64,{base64_image2}"
              #   }
              # },
            ]
          } 
        ],
        "max_tokens": 750,
    }
    response = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
    data = response.json()
    code = data['choices'][0]['message']['content'].replace('```python', '').replace('```', '')
    print(code)
    exec(code)
    # for line in code.split('\n'):
    #     if line.startswith('time.') or line.startswith('pyautogui.'):
    #         eval(line)

def mainloop():
    init_vim_controls()
    # send_prompt("Mach ne neue datei")
    # send_prompt("Mach Sublime auf und schreib Code für eine HTML-Seite mit Hello World mit Tailwind")
    # send_prompt("""Open Sublime and write a new file with a code for a HTML page with Tailwind, which just shows hello world.""")
    #send_prompt("focus on sublime text")
    # send_prompt("Play bout to lose it")
    

mainloop()
