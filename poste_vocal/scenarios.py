"""Scénarios de démonstration : chacun enchaîne événements simulés et questions à l'assistant."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List

from .assistant import Assistant
from .simulator import Fault, Substation


@dataclass
class Trace:
    t: List[float] = field(default_factory=list)
    i: Dict[int, List[float]] = field(default_factory=lambda: {n: [] for n in range(1, 6)})
    v_bus: List[float] = field(default_factory=list)
    temp: List[float] = field(default_factory=list)
    closed: Dict[int, List[bool]] = field(default_factory=lambda: {n: [] for n in range(1, 6)})
    markers: List[tuple] = field(default_factory=list)       # (t, texte)
    transcript: List[tuple] = field(default_factory=list)    # (t, "operateur"|"assistant", texte)


class Runner:
    def __init__(self, seed: int = 7):
        self.sub = Substation(seed=seed)
        self.bot = Assistant(self.sub)
        self.tr = Trace()

    def advance(self, seconds: float, dt: float = 0.1):
        for _ in range(int(round(seconds / dt))):
            self.sub.step(dt)
            self.tr.t.append(self.sub.t)
            for n, f in self.sub.feeders.items():
                self.tr.i[n].append(f.i_a)
                self.tr.closed[n].append(f.closed)
            self.tr.v_bus.append(self.sub.v_bus_kv)
            self.tr.temp.append(self.sub.tr_temp)

    def ask(self, text: str) -> str:
        ans = self.bot.handle(text)
        self.tr.transcript.append((round(self.sub.t, 1), "operateur", text))
        self.tr.transcript.append((round(self.sub.t, 1), "assistant", ans))
        return ans

    def mark(self, text: str):
        self.tr.markers.append((self.sub.t, text))


def service_normal(r: Runner):
    r.advance(5)
    r.ask("Donne-moi l'état du poste")
    r.ask("Quelle est la charge du départ 3 ?")
    r.ask("Y a-t-il un défaut actif ?")
    r.ask("What is the voltage on the busbar?")
    r.ask("Réglages de la protection du départ 2")


def surcharge_d3(r: Runner):
    r.advance(5)
    r.ask("Quelle est la charge du départ 3 ?")
    r.sub.set_load_factor(3, 2.2)
    r.mark("surcharge D3 x2,2")
    r.advance(4)
    r.ask("Y a-t-il un défaut actif ?")
    r.ask("Courant du départ 3")
    r.advance(25)
    r.ask("État du départ 3")
    r.ask("Acquitter les alarmes")
    r.ask("Y a-t-il un défaut actif ?")


def defaut_phase_d2(r: Runner):
    r.advance(5)
    r.sub.inject_fault(Fault(2, "ph-ph", distance_km=25.0))
    r.mark("défaut biphasé D2, 25 km")
    r.advance(3)
    r.ask("Y a-t-il un défaut actif ?")
    r.ask("État du départ 2")
    r.ask("Acquitter les alarmes")
    r.ask("Ferme le départ 2")
    r.ask("Confirme")
    r.advance(3)
    r.ask("Charge du départ 2")


def defaut_terre_d4(r: Runner):
    r.advance(5)
    r.sub.inject_fault(Fault(4, "ph-terre", distance_km=6.0))
    r.mark("défaut phase-terre D4")
    r.advance(3)
    r.ask("Y a-t-il un défaut actif ?")
    r.ask("What is the status of feeder four?")


def arret_general(r: Runner):
    r.advance(5)
    r.sub.inject_fault(Fault(None, "jdb"))
    r.mark("défaut jeu de barres")
    r.advance(2)
    r.ask("État du poste")
    r.ask("Y a-t-il un défaut actif ?")
    r.ask("Tension du jeu de barres")
    r.ask("Ferme le départ 1")
    r.ask("Confirme")
    r.ask("Acquitter les alarmes")
    r.sub.reset()
    r.mark("réarmement")
    r.advance(2)
    r.ask("Ferme le départ 1")
    r.ask("Confirme")
    r.advance(2)
    r.ask("Charge du départ 1")


SCENARIOS: Dict[str, Callable[[Runner], None]] = {
    "service_normal": service_normal,
    "surcharge_d3": surcharge_d3,
    "defaut_phase_d2": defaut_phase_d2,
    "defaut_terre_d4": defaut_terre_d4,
    "arret_general": arret_general,
}


def run(name: str, seed: int = 7) -> Runner:
    r = Runner(seed)
    SCENARIOS[name](r)
    return r
