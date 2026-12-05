"""Entrée / sortie voix. Les dépendances audio sont optionnelles et importées à la demande.

STT : Vosk (hors ligne, modèle fr) ou SpeechRecognition (API Google).
TTS : pyttsx3 (hors ligne) ou gTTS (en ligne, écrit un mp3).
Sans backend audio, l'assistant tourne en mode texte : même logique, mêmes réponses.
"""
from __future__ import annotations

import json
import sys
from typing import Callable, Optional


class TextIO:
    """Mode texte : clavier -> console. Sert aussi de double de test."""

    def listen(self) -> Optional[str]:
        try:
            line = input("> ")
        except EOFError:
            return None
        return line.strip() or ""

    def say(self, text: str) -> None:
        print(text)


class SpeechRecognitionSTT:
    def __init__(self, language: str = "fr-FR"):
        import speech_recognition as sr   # pip install SpeechRecognition pyaudio
        self.sr = sr
        self.rec = sr.Recognizer()
        self.language = language

    def listen(self) -> Optional[str]:
        with self.sr.Microphone() as src:
            self.rec.adjust_for_ambient_noise(src, duration=0.5)
            audio = self.rec.listen(src, phrase_time_limit=6)
        try:
            return self.rec.recognize_google(audio, language=self.language)
        except self.sr.UnknownValueError:
            return ""


class VoskSTT:
    def __init__(self, model_path: str, rate: int = 16000):
        import pyaudio                      # pip install vosk pyaudio
        from vosk import KaldiRecognizer, Model
        self.rate = rate
        self.rec = KaldiRecognizer(Model(model_path), rate)
        self.stream = pyaudio.PyAudio().open(format=pyaudio.paInt16, channels=1, rate=rate,
                                             input=True, frames_per_buffer=4000)

    def listen(self) -> Optional[str]:
        while True:
            data = self.stream.read(4000, exception_on_overflow=False)
            if self.rec.AcceptWaveform(data):
                return json.loads(self.rec.Result()).get("text", "")


class Pyttsx3TTS:
    def __init__(self, rate: int = 165):
        import pyttsx3                      # pip install pyttsx3
        self.engine = pyttsx3.init()
        self.engine.setProperty("rate", rate)

    def say(self, text: str) -> None:
        print(text)
        self.engine.say(text)
        self.engine.runAndWait()


class GTTSTTS:
    def __init__(self, lang: str = "fr", out_path: str = "reponse.mp3"):
        from gtts import gTTS               # pip install gTTS
        self._gtts, self.lang, self.out = gTTS, lang, out_path

    def say(self, text: str) -> None:
        print(text)
        self._gtts(text=text, lang=self.lang).save(self.out)


class VoiceIO:
    """Assemble un STT et un TTS ; chacun peut être remplacé par TextIO."""

    def __init__(self, stt=None, tts=None):
        self.stt = stt or TextIO()
        self.tts = tts or TextIO()

    def listen(self) -> Optional[str]:
        return self.stt.listen()

    def say(self, text: str) -> None:
        self.tts.say(text)


def build_io(stt: str = "text", tts: str = "text", vosk_model: str = "") -> VoiceIO:
    s = {"text": TextIO, "sr": SpeechRecognitionSTT}.get(stt)
    if stt == "vosk":
        if not vosk_model:
            sys.exit("--vosk-model est obligatoire avec --stt vosk")
        s_obj = VoskSTT(vosk_model)
    else:
        s_obj = s()
    t_obj = {"text": TextIO, "pyttsx3": Pyttsx3TTS, "gtts": GTTSTTS}[tts]()
    return VoiceIO(s_obj, t_obj)
