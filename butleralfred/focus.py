
- A list of windows and a focus(window_id) function to activate it


Here are all windows:
active_window = {}
all_windows = {}
To focus on a window (if you want to do that, if you are at the right window you don't), do e.g. focus(1) (0-based index of array), USE the int array item one for less errors.

ONLY RESPOND WITH RAW PYTHON CODE! Use the pyautogui and focus(window_id)

If you want to focus on a window, use focus(window_id) which has the following definition (dont repeat this code in your output):
def focus(title):
    if isinstance(title, int):
        window = pyautogui.getWindowsWithTitle(title)
    else:
        window = pyautogui.getWindowsWithTitle(title)
    if window:
        window[0].activate()
    sleep(0.3)

