"""Ligne de commande : boucle d'écoute, scénarios, dashboard."""
from __future__ import annotations

import argparse
import sys

from .assistant import Assistant
from .scenarios import SCENARIOS, run
from .simulator import Substation
from .speech import build_io


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="poste-vocal", description="Assistant vocal pour poste 60/22 kV")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("ecoute", help="boucle interactive (texte par défaut, voix avec --stt/--tts)")
    a.add_argument("--stt", choices=["text", "sr", "vosk"], default="text")
    a.add_argument("--tts", choices=["text", "pyttsx3", "gtts"], default="text")
    a.add_argument("--vosk-model", default="")
    a.add_argument("--step", type=float, default=2.0, help="secondes simulées entre deux phrases")

    s = sub.add_parser("scenario", help="rejoue un scénario de démo")
    s.add_argument("nom", choices=sorted(SCENARIOS))

    d = sub.add_parser("dashboard", help="dashboard web local")
    d.add_argument("--port", type=int, default=8080)

    args = ap.parse_args(argv)

    if args.cmd == "scenario":
        r = run(args.nom)
        for t, who, text in r.tr.transcript:
            print(f"[{t:6.1f}s] {who:>9}: {text}")
        return 0
    if args.cmd == "dashboard":
        from .dashboard import serve
        serve(args.port)
        return 0

    io = build_io(args.stt, args.tts, args.vosk_model)
    sim = Substation()
    bot = Assistant(sim)
    io.say("Assistant poste prêt. Dites aide pour la liste des commandes. Dites quitter pour sortir.")
    while True:
        heard = io.listen()
        if heard is None or heard.lower().strip() in {"quitter", "exit", "quit"}:
            break
        if not heard:
            io.say("Je n'ai rien entendu.")
            continue
        sim.run(args.step)
        io.say(bot.handle(heard))
    return 0


if __name__ == "__main__":
    sys.exit(main())
