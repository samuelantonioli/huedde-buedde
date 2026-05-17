class NuclearIntent:
    def __init__(self):
        # Basis-Mapping
        self.default_actions = {
            "klick": lambda: pyautogui.click(),
            "rechtsklick": lambda: pyautogui.rightClick(),
            "doppelklick": lambda: pyautogui.doubleClick(),
            "tapp": lambda: pyautogui.hotkey('command', 'tab'),
            "kopieren": lambda: pyautogui.hotkey('command', 'c'),
            "einfügen": lambda: pyautogui.hotkey('command', 'v'),
            "zurück": lambda: pyautogui.hotkey('command', 'z'),
            # Xtreme Tab/Space Support
            "desktop links": lambda: pyautogui.hotkey('control', 'left'),
            "desktop rechts": lambda: pyautogui.hotkey('control', 'right'),
            "tab links": lambda: pyautogui.hotkey('control', 'shift', 'tab'),
            "tab rechts": lambda: pyautogui.hotkey('control', 'tab')
        }
        self.custom_hotkeys = self.load_custom_hotkeys()

    def load_custom_hotkeys(self):
        # Hier kannst du via JSON laden oder direkt erweitern
        return {
            "browser": lambda: pyautogui.hotkey('command', 'option', '1'),
            "poker": lambda: pyautogui.hotkey('command', 'option', '2'),
        }

    def match_and_execute(self, text):
        t = text.lower().strip()
        
        # --- SPEZIAL-LOGIK: CMD + ZAHL (Direkt-Tab-Wahl) ---
        # Erkennt "Tab 1", "Tab 2", etc.
        if "tab" in t and any(char.isdigit() for char in t):
            num = ''.join(filter(str.isdigit(), t))
            if num:
                pyautogui.hotkey('command', num)
                return True

        # --- SEMANTISCHES MATCHING ---
        all_keys = list(self.default_actions.keys()) + list(self.custom_hotkeys.keys())
        embeddings = intent_model.encode(all_keys, convert_to_tensor=True)
        query_emb = intent_model.encode(t, convert_to_tensor=True)
        hits = util.semantic_search(query_emb, embeddings, top_k=1)
        
        if hits[0][0]['score'] > 0.7:
            matched_key = all_keys[hits[0][0]['corpus_id']]
            
            # Action ausführen
            if matched_key in self.default_actions:
                self.default_actions[matched_key]()
            elif matched_key in self.custom_hotkeys:
                self.custom_hotkeys[matched_key]()
            return True
        return False
