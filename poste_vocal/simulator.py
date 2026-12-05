"""Simulateur de poste 60/22 kV : transformateur, jeu de barres 22 kV, départs MT et protections.

Le modèle reste volontairement simple (régime quasi-stationnaire, pas de temps fixe) :
- la charge de chaque départ suit un profil journalier + bruit reproductible (graine fixe),
- les courants de défaut viennent d'une impédance de source (puissance de court-circuit
  du jeu de barres) et d'une impédance linéique de câble,
- le neutre MT est mis à la terre par résistance (limitation du courant de défaut terre),
- les protections sont celles d'un départ MT classique : ANSI 50/51 (phase), 50N/51N (terre),
  plus 27/59 (tension), 81 (fréquence), 49 (image thermique transfo) et 87B (différentielle JdB).
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional

V_NOM_KV = 22.0
SQRT3 = math.sqrt(3.0)

# Courbe IEC 60255 "standard inverse"
IDMT_K, IDMT_ALPHA = 0.14, 0.02


def idmt_time(i_ratio: float, tms: float) -> float:
    """Temps de déclenchement (s) pour un rapport I/Is, courbe SI."""
    if i_ratio <= 1.0:
        return math.inf
    return tms * IDMT_K / (i_ratio ** IDMT_ALPHA - 1.0)


@dataclass
class Alarm:
    t: float
    code: str          # ex. "51", "50", "51N", "87B", "49", "27"
    device: str        # ex. "D3", "JdB", "TR1"
    message: str
    level: str = "alarm"   # "alarm" ou "trip"
    active: bool = True
    acked: bool = False


@dataclass
class Fault:
    feeder: Optional[int]      # None = défaut sur le jeu de barres
    kind: str                  # "ph-ph", "ph-terre", "jdb"
    distance_km: float = 3.0


@dataclass
class Feeder:
    num: int
    name: str
    in_a: float                # courant assigné (A)
    p_base_mw: float
    pf: float
    phase_h: float             # déphasage du profil journalier (h)
    # réglages protections
    is_51: float = 0.0         # seuil 51 (A)
    tms: float = 0.2
    i_50: float = 0.0          # seuil 50 (A)
    is_51n: float = 60.0       # seuil 51N (A), temps défini
    t_51n: float = 0.5
    closed: bool = True
    load_factor: float = 1.0   # multiplicateur utilisé par les scénarios (surcharge)
    # état dynamique
    acc_51: float = 0.0        # intégrale d'échauffement de la courbe IDMT
    acc_51n: float = 0.0
    i_a: float = 0.0
    p_mw: float = 0.0
    q_mvar: float = 0.0
    locked_out: bool = False

    def __post_init__(self):
        if not self.is_51:
            self.is_51 = round(1.2 * self.in_a)
        if not self.i_50:
            self.i_50 = round(8.0 * self.in_a)


class Substation:
    """Poste 60/22 kV, un transformateur, cinq départs MT."""

    def __init__(self, seed: int = 7, t0_h: float = 10.0):
        self.rng = random.Random(seed)
        self.t = 0.0
        self.t0_h = t0_h
        self.s_sc_mva = 200.0          # puissance de court-circuit au JdB 22 kV
        self.r_neutral = 42.3          # ohms, limite le courant de défaut terre à ~300 A
        self.z_km = 0.35               # ohm/km (câble MT)
        self.tr_mva = 25.0
        self.tr_temp = 48.0
        self.tr_amb = 25.0
        self.incomer_closed = True
        self.freq_hz = 50.0
        self.v_bus_kv = V_NOM_KV
        self.feeders: Dict[int, Feeder] = {
            1: Feeder(1, "Zone industrielle", 250, 5.2, 0.90, 0.0),
            2: Feeder(2, "Ville nord", 200, 3.9, 0.95, 1.5),
            3: Feeder(3, "Ville sud", 160, 3.6, 0.95, 2.5),
            4: Feeder(4, "Rural Ouled Teima", 120, 1.9, 0.85, -1.0),
            5: Feeder(5, "Pompage irrigation", 160, 2.8, 0.82, 4.0),
        }
        self.alarms: List[Alarm] = []
        self.fault: Optional[Fault] = None
        self.log: List[tuple] = []     # (t, texte) journal des événements
        self._update_measurements(0.0)

    # ---- outils -------------------------------------------------------
    def hour(self) -> float:
        return (self.t0_h + self.t / 3600.0) % 24.0

    def _profile(self, f: Feeder) -> float:
        h = self.hour() + f.phase_h
        return 0.78 + 0.22 * math.sin(2 * math.pi * (h - 8.0) / 24.0)

    def _event(self, text: str):
        self.log.append((round(self.t, 2), text))

    def active_alarms(self) -> List[Alarm]:
        return [a for a in self.alarms if a.active]

    def _raise(self, code: str, device: str, msg: str, level: str = "alarm"):
        for a in self.alarms:
            if a.active and a.code == code and a.device == device and a.level == level:
                return
        self.alarms.append(Alarm(self.t, code, device, msg, level))
        self._event(f"{level.upper()} {code} {device}: {msg}")

    def _clear(self, code: str, device: str):
        for a in self.alarms:
            if a.active and a.code == code and a.device == device and a.level == "alarm":
                a.active = False

    # ---- calcul des mesures ----------------------------------------------
    def fault_current(self, fault: Fault) -> float:
        zs = V_NOM_KV ** 2 / self.s_sc_mva
        if fault.kind == "jdb":
            return V_NOM_KV * 1000 / (SQRT3 * zs)
        zl = self.z_km * fault.distance_km
        if fault.kind == "ph-ph":
            return V_NOM_KV * 1000 / (2 * (zs + zl))
        # ph-terre : limité par la résistance de neutre
        return V_NOM_KV * 1000 / SQRT3 / math.hypot(self.r_neutral + 0.0, zs + zl)

    def _update_measurements(self, dt: float):
        total_s = 0.0
        for f in self.feeders.values():
            if f.closed and self.incomer_closed:
                noise = 1.0 + 0.01 * (self.rng.random() - 0.5)
                f.p_mw = f.p_base_mw * self._profile(f) * f.load_factor * noise
                f.q_mvar = f.p_mw * math.tan(math.acos(f.pf))
                s = math.hypot(f.p_mw, f.q_mvar)
                f.i_a = s * 1e6 / (SQRT3 * V_NOM_KV * 1000)
            else:
                f.p_mw = f.q_mvar = f.i_a = 0.0
            total_s += math.hypot(f.p_mw, f.q_mvar)
        self.tr_load_mva = total_s
        k = total_s / self.tr_mva
        # tension JdB : chute dans le transfo (uk ≈ 10 %)
        if self.incomer_closed:
            self.v_bus_kv = V_NOM_KV * (1.03 - 0.10 * k * 0.8)
            self.freq_hz = 50.0 + 0.02 * math.sin(self.t / 7.0)
        else:
            self.v_bus_kv = 0.0
            self.freq_hz = 0.0
        # image thermique : constante de temps ramenée à 20 min pour la démo
        target = self.tr_amb + 55.0 * k ** 2 if self.incomer_closed else self.tr_amb
        tau = 1200.0
        if dt > 0:
            self.tr_temp += (target - self.tr_temp) * (1 - math.exp(-dt / tau))

    # ---- protections ------------------------------------------------------
    def _trip_feeder(self, f: Feeder, code: str, msg: str):
        f.closed = False
        f.acc_51 = f.acc_51n = 0.0
        self._raise(code, f"D{f.num}", msg, "trip")

    def _protections(self, dt: float):
        flt = self.fault
        # défaut JdB : différentielle 87B, instantanée -> blackout
        if flt and flt.kind == "jdb" and self.incomer_closed:
            self.incomer_closed = False
            for f in self.feeders.values():
                f.closed = False
                f.locked_out = True
            self._raise("87B", "JdB", "différentielle jeu de barres, blackout poste", "trip")
            self._raise("86", "JdB", "relais de verrouillage actif, réenclenchement bloqué", "trip")
            self.fault = None
            return
        for f in self.feeders.values():
            if not f.closed:
                self._clear("49", f"D{f.num}")
                continue
            i_load = f.i_a
            i_meas = f.i_a
            i_earth = 0.0
            if flt and flt.feeder == f.num:
                i_f = self.fault_current(flt)
                if flt.kind == "ph-ph":
                    i_meas = max(i_meas, i_f)
                else:
                    i_earth = i_f
            # surcharge simple (alarme avant déclenchement)
            if i_load > f.in_a:
                self._raise("49", f"D{f.num}", f"surcharge, {i_load:.0f} A pour In = {f.in_a:.0f} A")
            else:
                self._clear("49", f"D{f.num}")
            if i_meas >= f.i_50:
                self._trip_feeder(f, "50", f"maximum de courant instantané, {i_meas:.0f} A")
                continue
            if i_meas > f.is_51:
                t_op = idmt_time(i_meas / f.is_51, f.tms)
                f.acc_51 += dt / t_op
                if f.acc_51 >= 1.0:
                    self._trip_feeder(f, "51", f"maximum de courant temporisé, {i_meas:.0f} A")
                    continue
            else:
                f.acc_51 = max(0.0, f.acc_51 - dt / 20.0)
            if i_earth > f.is_51n:
                f.acc_51n += dt / f.t_51n
                if f.acc_51n >= 1.0:
                    self._trip_feeder(f, "51N", f"défaut terre, {i_earth:.0f} A")
                    continue
            else:
                f.acc_51n = 0.0
        # un défaut dont le départ est ouvert disparaît
        if flt and flt.feeder is not None and not self.feeders[flt.feeder].closed:
            self._event(f"défaut éliminé sur D{flt.feeder}")
            self.fault = None
        # tension et fréquence
        if self.incomer_closed:
            if self.v_bus_kv < 0.9 * V_NOM_KV:
                self._raise("27", "JdB", f"minimum de tension, {self.v_bus_kv:.1f} kV")
            else:
                self._clear("27", "JdB")
            if self.v_bus_kv > 1.1 * V_NOM_KV:
                self._raise("59", "JdB", f"maximum de tension, {self.v_bus_kv:.1f} kV")
            else:
                self._clear("59", "JdB")
            if abs(self.freq_hz - 50.0) > 0.5:
                self._raise("81", "JdB", f"écart de fréquence, {self.freq_hz:.2f} Hz")
            else:
                self._clear("81", "JdB")
        # image thermique transfo
        if self.tr_temp > 95:
            self._raise("49", "TR1", f"température huile {self.tr_temp:.0f} °C, seuil alarme 95 °C")
        if self.tr_temp > 105 and self.incomer_closed:
            self.incomer_closed = False
            self._raise("49", "TR1", "température huile > 105 °C, déclenchement", "trip")

    # ---- API ----------------------------------------------------------------
    def step(self, dt: float = 0.1):
        self.t += dt
        self._update_measurements(dt)
        self._protections(dt)
        # le courant de défaut est visible sur le départ en défaut tant qu'il est fermé
        flt = self.fault
        if flt and flt.feeder is not None and self.feeders[flt.feeder].closed:
            f = self.feeders[flt.feeder]
            if flt.kind == "ph-ph":
                f.i_a = max(f.i_a, self.fault_current(flt))

    def run(self, seconds: float, dt: float = 0.1):
        n = int(round(seconds / dt))
        for _ in range(n):
            self.step(dt)

    def inject_fault(self, fault: Fault):
        self.fault = fault
        where = "JdB" if fault.feeder is None else f"D{fault.feeder}"
        self._event(f"défaut injecté ({fault.kind}) sur {where}")

    def set_load_factor(self, feeder: int, k: float):
        self.feeders[feeder].load_factor = k
        self._event(f"charge D{feeder} x{k:.2f}")

    def open_breaker(self, feeder: int):
        self.feeders[feeder].closed = False
        self._event(f"D{feeder} ouvert (manoeuvre)")

    def close_breaker(self, feeder: int) -> bool:
        f = self.feeders[feeder]
        if f.locked_out or not self.incomer_closed:
            return False
        f.closed = True
        f.acc_51 = f.acc_51n = 0.0
        self._event(f"D{feeder} fermé (manoeuvre)")
        return True

    def reset(self):
        """Réarmement après blackout : ferme l'arrivée, lève les verrouillages."""
        self.incomer_closed = True
        for f in self.feeders.values():
            f.locked_out = False
        self._event("réarmement poste, arrivée fermée")

    def ack_all(self) -> int:
        n = 0
        for a in self.alarms:
            if not a.acked:
                a.acked = True
                n += 1
            if a.level == "trip":
                a.active = False if a.acked else a.active
        return n

    def snapshot(self) -> dict:
        return {
            "t": round(self.t, 1),
            "v_bus_kv": round(self.v_bus_kv, 2),
            "freq_hz": round(self.freq_hz, 2),
            "incomer_closed": self.incomer_closed,
            "tr_load_mva": round(self.tr_load_mva, 2),
            "tr_temp_c": round(self.tr_temp, 1),
            "feeders": [
                {"num": f.num, "name": f.name, "closed": f.closed, "i_a": round(f.i_a, 1),
                 "p_mw": round(f.p_mw, 2), "q_mvar": round(f.q_mvar, 2),
                 "in_a": f.in_a, "load_pct": round(100 * f.i_a / f.in_a, 1)}
                for f in self.feeders.values()
            ],
            "alarms": [
                {"t": a.t, "code": a.code, "device": a.device, "message": a.message,
                 "level": a.level, "acked": a.acked}
                for a in self.active_alarms()
            ],
        }
