"""Logique de dialogue : intentions -> lecture du simulateur -> phrase à dire.

Les manoeuvres (ouverture / fermeture de disjoncteur) demandent une confirmation orale
explicite avant d'être exécutées, avec expiration de la demande.
"""
from __future__ import annotations

import re
from typing import Optional

from .intents import Intent, classify
from .simulator import Substation, idmt_time

CONFIRM_TIMEOUT_S = 30.0

T = {
    "fr": {
        "no_feeder": "Quel départ ? Dites par exemple : départ 3.",
        "bad_feeder": "Le départ {n} n'existe pas. Les départs vont de 1 à 5.",
        "load": "Le départ {n}, {name}, débite {i:.0f} ampères, soit {pct:.0f} % de son courant assigné, pour {p} mégawatts.",
        "load_open": "Le départ {n} est ouvert, la charge est nulle.",
        "status_closed": "Le départ {n}, {name}, est fermé et en service.",
        "status_open": "Le départ {n}, {name}, est ouvert.",
        "status_trip": "Le départ {n}, {name}, est ouvert après déclenchement protection {codes}.",
        "summary": "Poste en service. Tension jeu de barres {v:.1f} kV, fréquence {f:.2f} hertz. Transformateur à {mva:.1f} MVA, huile à {temp:.0f} degrés. {nclosed} départs sur 5 fermés. {alarms}",
        "summary_ag": "Arrêt général. Le poste est hors tension, arrivée ouverte. {alarms}",
        "no_alarm": "Aucune alarme active.",
        "alarms_n": "{n} alarme active : ",
        "alarms_np": "{n} alarmes actives : ",
        "alarm_item": "protection {code} sur {dev}, {msg}",
        "faults_none": "Non, aucun défaut actif.",
        "faults_yes": "Oui, {n} défaut actif. ",
        "faults_yesp": "Oui, {n} défauts actifs. ",
        "voltage": "La tension du jeu de barres est de {v:.1f} kilovolts, soit {pu:.1f} % de la tension nominale.",
        "voltage_zero": "Le jeu de barres est hors tension.",
        "freq": "La fréquence est de {f:.2f} hertz.",
        "freq_zero": "Pas de fréquence mesurée, le poste est hors tension.",
        "trafo": "Transformateur : {mva:.1f} MVA sur {rated:.0f}, soit {pct:.0f} % de charge. Température d'huile {temp:.0f} degrés.",
        "settings": "Départ {n}. Protection 51 : seuil {is51:.0f} ampères, courbe standard inverse, TMS {tms}. Protection 50 : {i50:.0f} ampères. Protection 51N : {isn:.0f} ampères, temporisation {tn} seconde.",
        "ack": "{n} alarme acquittée.",
        "ackp": "{n} alarmes acquittées.",
        "ack0": "Rien à acquitter.",
        "ask_confirm": "Je dois {act} le départ {n}. Dites confirme pour exécuter, ou annule.",
        "act_open": "ouvrir", "act_close": "fermer",
        "done_open": "Départ {n} ouvert.",
        "done_close": "Départ {n} fermé.",
        "refuse_close": "Impossible de fermer le départ {n} : l'arrivée est ouverte ou le verrouillage est actif.",
        "already_open": "Le départ {n} est déjà ouvert.",
        "already_closed": "Le départ {n} est déjà fermé.",
        "nothing": "Je n'ai rien à confirmer.",
        "expired": "La demande de confirmation a expiré, rien n'a été exécuté.",
        "cancelled": "Manoeuvre annulée.",
        "unknown": "Je n'ai pas compris. Dites aide pour la liste des commandes.",
        "help": "Je peux donner la charge d'un départ, son état, ses réglages, le résumé du poste, les défauts actifs, la tension, la fréquence et le transformateur. Je peux aussi acquitter les alarmes et ouvrir ou fermer un départ après confirmation.",
        "est_time": "",
    },
    "en": {
        "no_feeder": "Which feeder? For example, say feeder 3.",
        "bad_feeder": "Feeder {n} does not exist. Feeders are numbered 1 to 5.",
        "load": "Feeder {n}, {name}, carries {i:.0f} amps, {pct:.0f} percent of its rated current, at {p} megawatts.",
        "load_open": "Feeder {n} is open, load is zero.",
        "status_closed": "Feeder {n}, {name}, is closed and in service.",
        "status_open": "Feeder {n}, {name}, is open.",
        "status_trip": "Feeder {n}, {name}, is open after a protection trip, {codes}.",
        "summary": "Substation energised. Busbar voltage {v:.1f} kV, frequency {f:.2f} hertz. Transformer at {mva:.1f} MVA, oil at {temp:.0f} degrees. {nclosed} of 5 feeders closed. {alarms}",
        "summary_ag": "General shutdown. The substation is de-energised, incomer open. {alarms}",
        "no_alarm": "No active alarm.",
        "alarms_n": "{n} active alarm: ",
        "alarms_np": "{n} active alarms: ",
        "alarm_item": "protection {code} on {dev}, {msg}",
        "faults_none": "No, there is no active fault.",
        "faults_yes": "Yes, {n} active fault. ",
        "faults_yesp": "Yes, {n} active faults. ",
        "voltage": "Busbar voltage is {v:.1f} kilovolts, {pu:.1f} percent of nominal.",
        "voltage_zero": "The busbar is de-energised.",
        "freq": "Frequency is {f:.2f} hertz.",
        "freq_zero": "No frequency measured, the substation is de-energised.",
        "trafo": "Transformer: {mva:.1f} MVA out of {rated:.0f}, {pct:.0f} percent load. Oil temperature {temp:.0f} degrees.",
        "settings": "Feeder {n}. Protection 51: pickup {is51:.0f} amps, standard inverse curve, TMS {tms}. Protection 50: {i50:.0f} amps. Protection 51N: {isn:.0f} amps, delay {tn} second.",
        "ack": "{n} alarm acknowledged.",
        "ackp": "{n} alarms acknowledged.",
        "ack0": "Nothing to acknowledge.",
        "ask_confirm": "I am about to {act} feeder {n}. Say confirm to execute, or cancel.",
        "act_open": "open", "act_close": "close",
        "done_open": "Feeder {n} opened.",
        "done_close": "Feeder {n} closed.",
        "refuse_close": "Cannot close feeder {n}: the incomer is open or the lockout is active.",
        "already_open": "Feeder {n} is already open.",
        "already_closed": "Feeder {n} is already closed.",
        "nothing": "There is nothing to confirm.",
        "expired": "The confirmation request expired, nothing was executed.",
        "cancelled": "Operation cancelled.",
        "unknown": "I did not understand. Say help for the list of commands.",
        "help": "I can give a feeder's load, status and settings, the substation summary, active faults, voltage, frequency and the transformer. I can also acknowledge alarms and open or close a feeder after confirmation.",
        "est_time": "",
    },
}


class Assistant:
    def __init__(self, sub: Substation):
        self.sub = sub
        self._pending: Optional[tuple] = None   # (action, feeder, t_request)
        self.last_intent: Optional[Intent] = None

    # -- helpers --
    def _alarms_sentence(self, tx) -> str:
        al = self.sub.active_alarms()
        if not al:
            return tx["no_alarm"]
        head = (tx["alarms_n"] if len(al) == 1 else tx["alarms_np"]).format(n=len(al))
        return head + "; ".join(
            tx["alarm_item"].format(code=a.code, dev=a.device, msg=a.message) for a in al[:4]) + "."

    def _feeder(self, it: Intent, tx):
        if it.feeder is None:
            return None, tx["no_feeder"]
        if it.feeder not in self.sub.feeders:
            return None, tx["bad_feeder"].format(n=it.feeder)
        return self.sub.feeders[it.feeder], None

    # -- point d'entrée --
    def handle(self, text: str) -> str:
        out = self._handle(text)
        if self.last_intent and self.last_intent.lang == "fr":
            out = re.sub(r"(\d)\.(\d)", r"\1,\2", out)
        return out

    def _handle(self, text: str) -> str:
        it = classify(text)
        self.last_intent = it
        tx = T[it.lang]
        s = self.sub
        name = it.name

        # une confirmation en attente expire
        if self._pending and s.t - self._pending[2] > CONFIRM_TIMEOUT_S:
            self._pending = None
            if name == "confirm":
                return tx["expired"]

        if name == "confirm":
            if not self._pending:
                return tx["nothing"]
            act, num, _ = self._pending
            self._pending = None
            if act == "open":
                s.open_breaker(num)
                return tx["done_open"].format(n=num)
            if s.close_breaker(num):
                return tx["done_close"].format(n=num)
            return tx["refuse_close"].format(n=num)
        if name == "cancel":
            was = self._pending is not None
            self._pending = None
            return tx["cancelled"] if was else tx["nothing"]

        if name in ("feeder_load", "feeder_status", "protection_settings", "open_breaker", "close_breaker"):
            f, err = self._feeder(it, tx)
            if err:
                return err
            if name == "feeder_load":
                if not f.closed:
                    return tx["load_open"].format(n=f.num)
                p = f"{f.p_mw:.1f}".replace(".", ",") if it.lang == "fr" else f"{f.p_mw:.1f}"
                return tx["load"].format(n=f.num, name=f.name, i=f.i_a, pct=100 * f.i_a / f.in_a, p=p)
            if name == "feeder_status":
                if f.closed:
                    return tx["status_closed"].format(n=f.num, name=f.name)
                codes = [a.code for a in s.alarms if a.device == f"D{f.num}" and a.level == "trip"]
                if codes:
                    return tx["status_trip"].format(n=f.num, name=f.name, codes=", ".join(sorted(set(codes))))
                return tx["status_open"].format(n=f.num, name=f.name)
            if name == "protection_settings":
                return tx["settings"].format(n=f.num, is51=f.is_51, tms=f.tms, i50=f.i_50,
                                             isn=f.is_51n, tn=f.t_51n)
            if name == "open_breaker":
                if not f.closed:
                    return tx["already_open"].format(n=f.num)
                self._pending = ("open", f.num, s.t)
                return tx["ask_confirm"].format(act=tx["act_open"], n=f.num)
            if f.closed:
                return tx["already_closed"].format(n=f.num)
            self._pending = ("close", f.num, s.t)
            return tx["ask_confirm"].format(act=tx["act_close"], n=f.num)

        if name == "substation_summary":
            if not s.incomer_closed:
                return tx["summary_ag"].format(alarms=self._alarms_sentence(tx))
            n_closed = sum(f.closed for f in s.feeders.values())
            return tx["summary"].format(v=s.v_bus_kv, f=s.freq_hz, mva=s.tr_load_mva,
                                        temp=s.tr_temp, nclosed=n_closed,
                                        alarms=self._alarms_sentence(tx))
        if name == "active_faults":
            al = s.active_alarms()
            if not al:
                return tx["faults_none"]
            head = (tx["faults_yes"] if len(al) == 1 else tx["faults_yesp"]).format(n=len(al))
            return head + "; ".join(
                tx["alarm_item"].format(code=a.code, dev=a.device, msg=a.message) for a in al[:4]) + "."
        if name == "voltage":
            if s.v_bus_kv <= 0:
                return tx["voltage_zero"]
            return tx["voltage"].format(v=s.v_bus_kv, pu=100 * s.v_bus_kv / 22.0)
        if name == "frequency":
            return tx["freq"].format(f=s.freq_hz) if s.freq_hz > 0 else tx["freq_zero"]
        if name == "transformer":
            return tx["trafo"].format(mva=s.tr_load_mva, rated=s.tr_mva,
                                      pct=100 * s.tr_load_mva / s.tr_mva, temp=s.tr_temp)
        if name == "ack_alarms":
            n = s.ack_all()
            if n == 0:
                return tx["ack0"]
            return (tx["ack"] if n == 1 else tx["ackp"]).format(n=n)
        if name == "help":
            return tx["help"]
        return tx["unknown"]
