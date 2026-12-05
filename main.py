import threading
import requests
from datetime import datetime

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.storage.jsonstore import JsonStore

try:
    from plyer import tts
except Exception:
    tts = None

APP_URL = "https://openrouter.ai/api/v1/chat/completions"

class NehaApp(App):
    def build(self):
        self.title = "NEHA AI"
        self.store = JsonStore("neha_settings.json")
        self.api_key = self.store.get("settings").get("api_key", "") if self.store.exists("settings") else ""
        self.history = [{
            "role": "system",
            "content": "You are NEHA AI, a friendly female voice assistant. Reply briefly in the same language as the user, especially Hindi or Urdu."
        }]

        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        root.add_widget(Label(text="[b]NEHA AI[/b]\\nOnline + Offline Voice Assistant",
                              markup=True, font_size="24sp", size_hint_y=None, height=dp(70)))

        self.status = Label(text="Ready. Mic button dabakar bolo, ya message type karo.",
                            size_hint_y=None, height=dp(48))
        root.add_widget(self.status)

        self.key_input = TextInput(
            text=self.api_key, hint_text="OpenRouter API key yahan paste karo (sirf app mein)",
            password=True, multiline=False, size_hint_y=None, height=dp(48)
        )
        root.add_widget(self.key_input)

        save_btn = Button(text="Save API Key", size_hint_y=None, height=dp(48))
        save_btn.bind(on_press=self.save_key)
        root.add_widget(save_btn)

        self.chat = Label(text="NEHA: Hello! Main NEHA hoon. Aap mujhse baat kar sakte hain.",
                          halign="left", valign="top", size_hint_y=1)
        self.chat.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        root.add_widget(self.chat)

        self.question = TextInput(hint_text="Yahan apna message likho...",
                                  multiline=False, size_hint_y=None, height=dp(52))
        root.add_widget(self.question)

        row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
        mic_btn = Button(text="🎙 Speak")
        mic_btn.bind(on_press=self.listen)
        ask_btn = Button(text="Ask NEHA")
        ask_btn.bind(on_press=lambda *_: self.ask(self.question.text))
        row.add_widget(mic_btn)
        row.add_widget(ask_btn)
        root.add_widget(row)

        self.speak("Hello! Main NEHA hoon. Aap mujhse baat kar sakte hain.")
        return root

    def save_key(self, *_):
        self.api_key = self.key_input.text.strip()
        self.store.put("settings", api_key=self.api_key)
        self.status.text = "API key app mein save ho gayi."
        self.speak("API key saved.")

    def speak(self, text):
        try:
            if tts:
                tts.speak(text)
        except Exception:
            pass

    def listen(self, *_):
        self.status.text = "Listening ke liye Android speech window khul rahi hai..."
        try:
            from jnius import autoclass
            from android import activity
            Intent = autoclass("android.content.Intent")
            RecognizerIntent = autoclass("android.speech.RecognizerIntent")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                           RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "NEHA se baat karein")
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "hi-IN")
            activity.bind(on_activity_result=self.on_activity_result)
            PythonActivity.mActivity.startActivityForResult(intent, 7812)
        except Exception as e:
            self.status.text = "Mic error: " + str(e)

    def on_activity_result(self, request_code, result_code, intent):
        if request_code != 7812 or intent is None:
            self.status.text = "Voice input cancel hua."
            return
        try:
            results = intent.getStringArrayListExtra(
                autoclass("android.speech.RecognizerIntent").EXTRA_RESULTS
            )
            if results and results.size() > 0:
                phrase = str(results.get(0))
                self.question.text = phrase
                self.ask(phrase)
        except Exception as e:
            self.status.text = "Voice result error: " + str(e)

    def offline_answer(self, question):
        q = question.lower()
        if "time" in q or "waqt" in q or "samay" in q:
            return "Abhi time hai " + datetime.now().strftime("%I:%M %p")
        if "date" in q or "tareekh" in q:
            return "Aaj ki date hai " + datetime.now().strftime("%d-%m-%Y")
        if "hello" in q or "hi" in q or "salam" in q:
            return "Hello! Main NEHA hoon."
        if "your name" in q or "tumhara naam" in q or "naam kya" in q:
            return "Mera naam NEHA AI hai."
        return "Internet ya online AI available nahi hai. Main abhi basic offline mode mein hoon."

    def ask(self, question):
        question = (question or "").strip()
        if not question:
            self.status.text = "Pehle kuch bolo ya type karo."
            return
        self.question.text = ""
        self.status.text = "NEHA soch rahi hai..."
        self.chat.text = "You: " + question + "\\n\\nNEHA: Soch rahi hoon..."
        threading.Thread(target=self._ask_worker, args=(question,), daemon=True).start()

    def _ask_worker(self, question):
        answer = self.offline_answer(question)
        if self.api_key:
            try:
                self.history.append({"role": "user", "content": question})
                response = requests.post(
                    APP_URL,
                    headers={"Authorization": "Bearer " + self.api_key,
                             "Content-Type": "application/json"},
                    json={"model": "openrouter/free", "messages": self.history,
                          "max_tokens": 400},
                    timeout=45
                )
                response.raise_for_status()
                answer = response.json()["choices"][0]["message"]["content"].strip()
                self.history.append({"role": "assistant", "content": answer})
            except Exception:
                if self.history and self.history[-1].get("role") == "user":
                    self.history.pop()
        Clock.schedule_once(lambda dt: self._show_answer(question, answer), 0)

    def _show_answer(self, question, answer):
        self.chat.text = "You: " + question + "\\n\\nNEHA: " + answer
        self.status.text = "Ready."
        self.speak(answer)

if __name__ == "__main__":
    NehaApp().run()
