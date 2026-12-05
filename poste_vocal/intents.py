"""Compréhension des phrases : normalisation, extraction du numéro de départ, détection d'intention.

Règles par mots-clés pondérés, en français et en anglais. Pas de modèle appris : c'est voulu,
une phrase mal reconnue par la STT doit rester prévisible. Un rapprochement approché (difflib)
rattrape les petites erreurs de reconnaissance ("depart" -> "départ", "alarme" -> "alarm").
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, List, Optional

NUMBERS = {
    "un": 1, "une": 1, "premier": 1, "one": 1, "first": 1,
    "deux": 2, "second": 2, "two": 2, "deuxieme": 2,
    "trois": 3, "three": 3, "troisieme": 3, "third": 3,
    "quatre": 4, "four": 4, "quatrieme": 4, "fourth": 4,
    "cinq": 5, "five": 5, "cinquieme": 5, "fifth": 5,
}

# intention -> {mot-clé: poids}
KEYWORDS: Dict[str, Dict[str, float]] = {
    "feeder_load": {"charge": 2, "courant": 2, "ampere": 2, "amperes": 2, "load": 2, "current": 2,
                    "puissance": 1.5, "power": 1.5, "mw": 1, "consomme": 1.5, "combien": 0.5},
    "feeder_status": {"etat": 2, "status": 2, "ferme": 1.5, "ouvert": 1.5, "closed": 1.5, "open": 1.5,
                      "disjoncteur": 1.5, "breaker": 1.5, "state": 2, "en service": 1.5},
    "substation_summary": {"poste": 2, "resume": 2, "summary": 2, "situation": 2, "general": 1.5,
                           "overview": 2, "global": 1.5, "substation": 2},
    "active_faults": {"defaut": 3, "fault": 3, "alarme": 3, "alarmes": 3, "alarm": 3, "alarms": 3,
                      "declenchement": 2, "trip": 2, "tripped": 2, "declenche": 2, "anomalie": 2,
                      "probleme": 1.5, "protection": 0.5},
    "voltage": {"tension": 3, "voltage": 3, "kv": 1.5, "volt": 2, "volts": 2, "jeu de barres": 1, "busbar": 1},
    "frequency": {"frequence": 3, "frequency": 3, "hertz": 2, "hz": 2},
    "transformer": {"transformateur": 3, "transfo": 3, "transformer": 3, "huile": 2, "temperature": 2,
                    "oil": 2, "mva": 1.5},
    "protection_settings": {"reglage": 3, "reglages": 3, "seuil": 3, "settings": 3, "setting": 3,
                            "threshold": 3, "tms": 2, "ansi": 2},
    "ack_alarms": {"acquitter": 4, "acquitte": 4, "acquittement": 4, "acknowledge": 4, "ack": 3,
                   "quittance": 4.5, "reset alarms": 3},
    "open_breaker": {"ouvre": 4, "ouvrir": 4, "ouvrez": 4, "open": 3, "declenche le": 1},
    "close_breaker": {"ferme": 2.2, "fermer": 4, "fermez": 4, "close": 3, "enclenche": 4, "reenclenche": 4},
    "confirm": {"confirme": 5, "confirmer": 5, "confirm": 5, "oui": 3, "yes": 3},
    "cancel": {"annule": 5, "annuler": 5, "cancel": 5, "non": 3, "abort": 4},
    "help": {"aide": 4, "help": 4, "que peux": 2, "what can": 2, "commandes": 3, "commands": 3},
}

# mots qui renforcent une intention et empêchent la confusion avec une autre
NEGATIVE_FOR_STATUS = {"charge", "courant", "load", "current", "ampere", "amperes", "puissance"}


@dataclass
class Intent:
    name: str
    feeder: Optional[int]
    lang: str
    score: float
    text: str


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def detect_lang(norm: str) -> str:
    en = {"what", "is", "the", "of", "feeder", "load", "fault", "any", "there", "open", "close",
          "show", "status", "voltage", "frequency", "active", "please", "how", "much", "current",
          "summary", "settings", "acknowledge", "transformer", "temperature", "yes", "cancel", "help",
          "busbar", "alarms", "alarm", "tripped"}
    fr = {"quelle", "quel", "est", "le", "la", "du", "depart", "defaut", "de", "charge", "y", "a",
          "il", "etat", "tension", "frequence", "ouvre", "ferme", "acquitter", "alarmes", "poste",
          "transformateur", "donne", "moi", "combien", "oui", "non", "annule", "aide", "reglage"}
    words = norm.split()
    ne = sum(w in en for w in words)
    nf = sum(w in fr for w in words)
    return "en" if ne > nf else "fr"


def extract_feeder(norm: str) -> Optional[int]:
    m = re.search(r"\b(?:depart|feeder|d|dep|ligne|line)\s*(?:numero|number|n|no)?\s*([1-9])\b", norm)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(?:depart|feeder|dep)\s+(?:numero\s+|number\s+)?([a-z]+)\b", norm)
    if m and m.group(1) in NUMBERS:
        return NUMBERS[m.group(1)]
    m = re.search(r"\b([a-z]+)\s+(?:depart|feeder)\b", norm)
    if m and m.group(1) in NUMBERS:
        return NUMBERS[m.group(1)]
    m = re.search(r"\b([1-9])\b", norm)
    if m:
        return int(m.group(1))
    return None


def _fuzzy_words(norm: str) -> List[str]:
    vocab = {k for d in KEYWORDS.values() for k in d if " " not in k}
    out = []
    for w in norm.split():
        if w in vocab or len(w) < 5:
            out.append(w)
            continue
        close = difflib.get_close_matches(w, vocab, n=1, cutoff=0.82)
        out.append(close[0] if close else w)
    return out


def classify(text: str) -> Intent:
    norm = normalize(text)
    lang = detect_lang(norm)
    words = _fuzzy_words(norm)
    norm_fixed = " ".join(words)
    scores: Dict[str, float] = {}
    for intent, kws in KEYWORDS.items():
        s = 0.0
        for kw, w in kws.items():
            if " " in kw:
                if kw in norm_fixed:
                    s += w
            elif kw in words:
                s += w
        if s:
            scores[intent] = s
    if "feeder_status" in scores and any(w in NEGATIVE_FOR_STATUS for w in words):
        scores["feeder_status"] *= 0.4
    # "etat du poste" -> résumé, "etat du depart 3" -> état départ
    feeder = extract_feeder(norm_fixed)
    if "feeder_status" in scores and feeder is None and "substation_summary" in scores:
        scores["substation_summary"] += 2
    if "feeder_status" in scores and feeder is None and "substation_summary" not in scores:
        scores["substation_summary"] = scores["feeder_status"]
        del scores["feeder_status"]
    # une manoeuvre doit être dite à l'impératif, au début de la phrase :
    # "le départ 2 est-il fermé ?" est une question d'état, pas un ordre.
    for cmd in ("open_breaker", "close_breaker"):
        if cmd in scores:
            pos = [i for i, w in enumerate(words) if w in KEYWORDS[cmd]]
            question = pos and any(w in {"is", "are", "est", "sont", "does"} for w in words[:min(pos)])
            if not pos or min(pos) > 3 or question:
                scores.pop(cmd)
                if "feeder_status" not in scores:
                    scores["feeder_status"] = 2.5
    # un nombre de départ sans verbe clair : on garde le meilleur score
    if not scores:
        return Intent("unknown", feeder, lang, 0.0, text)
    # "confirme" ne doit pas gagner contre une vraie commande
    best = max(scores.items(), key=lambda kv: kv[1])
    return Intent(best[0], feeder, lang, best[1], text)
