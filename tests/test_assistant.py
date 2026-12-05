import json
import pathlib

import pytest

from poste_vocal.assistant import Assistant
from poste_vocal.intents import classify, extract_feeder, normalize
from poste_vocal.scenarios import SCENARIOS, run
from poste_vocal.simulator import Fault, Substation

HERE = pathlib.Path(__file__).parent


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("row", load("utterances.json"), ids=lambda r: r["text"])
def test_intent_dataset(row):
    it = classify(row["text"])
    assert it.name == row["intent"]
    if row["feeder"]:
        assert it.feeder == row["feeder"]


def test_heldout_accuracy_threshold():
    rows = load("utterances_heldout.json")
    ok = sum(classify(r["text"]).name == r["intent"] for r in rows)
    assert ok / len(rows) >= 0.85


def test_status_question_never_triggers_a_command():
    for q in ["le départ 2 est-il fermé ?", "est ce que le depart 4 est ouvert", "is feeder 3 open"]:
        assert classify(q).name == "feeder_status"


def test_stt_typos_are_tolerated():
    assert classify("quelle est la tention du jeu de barres").name == "voltage"
    assert classify("y a t il un defau actif").name == "active_faults"


def test_feeder_extraction():
    assert extract_feeder(normalize("départ 3")) == 3
    assert extract_feeder(normalize("feeder four")) == 4
    assert extract_feeder(normalize("départ numéro 2")) == 2
    assert extract_feeder(normalize("rien")) is None


def test_load_answer_contains_measurement():
    s = Substation(); s.run(2)
    a = Assistant(s)
    ans = a.handle("quelle est la charge du départ 3 ?")
    assert "départ 3" in ans.lower() and "ampères" in ans
    assert f"{s.feeders[3].i_a:.0f}" in ans


def test_english_in_english_out():
    s = Substation(); s.run(2)
    ans = Assistant(s).handle("what is the load of feeder 2")
    assert "carries" in ans and "amps" in ans


def test_unknown_feeder_number():
    s = Substation(); s.run(1)
    assert "n'existe pas" in Assistant(s).handle("charge du départ 9")


def test_breaker_needs_confirmation():
    s = Substation(); s.run(1)
    a = Assistant(s)
    assert "confirme" in a.handle("ouvre le départ 3").lower()
    assert s.feeders[3].closed                 # rien n'est fait avant la confirmation
    assert "ouvert" in a.handle("confirme")
    assert not s.feeders[3].closed


def test_cancel_and_expiry():
    s = Substation(); s.run(1)
    a = Assistant(s)
    a.handle("ouvre le départ 3")
    a.handle("annule")
    assert s.feeders[3].closed
    assert "rien" in a.handle("confirme")
    a.handle("ouvre le départ 3")
    s.run(40)                                   # > 30 s
    assert "expiré" in a.handle("confirme")
    assert s.feeders[3].closed


def test_confirm_without_request_does_nothing():
    s = Substation(); s.run(1)
    a = Assistant(s)
    a.handle("confirme")
    assert all(f.closed for f in s.feeders.values())


def test_active_fault_reported_after_trip():
    s = Substation(); s.run(1)
    a = Assistant(s)
    s.inject_fault(Fault(4, "ph-terre", 6.0)); s.run(1.5)
    ans = a.handle("y a-t-il un défaut actif ?")
    assert ans.startswith("Oui") and "51N" in ans and "D4" in ans


def test_general_shutdown_summary():
    s = Substation(); s.run(1)
    a = Assistant(s)
    s.inject_fault(Fault(None, "jdb")); s.run(1)
    assert "Arrêt général" in a.handle("état du poste")
    assert "hors tension" in a.handle("tension du jeu de barres")


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_every_scenario_runs(name):
    r = run(name)
    assert len(r.tr.transcript) >= 2
    assert len(r.tr.t) > 10


def test_scenario_arret_general_final_state():
    r = run("arret_general")
    assert r.sub.feeders[1].closed and r.sub.incomer_closed
    assert any("impossible" in t.lower() for _, w, t in r.tr.transcript if w == "assistant")
