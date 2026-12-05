import json
import threading
import urllib.parse
import urllib.request

from poste_vocal.cli import main
from poste_vocal.dashboard import make_server
from poste_vocal.speech import VoiceIO


def test_dashboard_api():
    srv = make_server(0)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        base = f"http://127.0.0.1:{port}"
        st = json.load(urllib.request.urlopen(base + "/api/state"))
        assert len(st["feeders"]) == 5
        q = urllib.parse.quote("quelle est la charge du départ 1 ?")
        rep = json.load(urllib.request.urlopen(base + f"/api/ask?q={q}"))
        assert "départ 1" in rep["reponse"]
        urllib.request.urlopen(base + "/api/fault?depart=1&type=ph-ph&km=1")
        for _ in range(2):
            st = json.load(urllib.request.urlopen(base + "/api/state"))
        assert any(a["code"] == "50" for a in st["alarms"])
        html = urllib.request.urlopen(base + "/").read().decode()
        assert "Poste 60/22 kV" in html
    finally:
        srv.shutdown()


def test_scenario_cli(capsys):
    assert main(["scenario", "service_normal"]) == 0
    out = capsys.readouterr().out
    assert "operateur" in out and "assistant" in out


def test_voice_loop_with_fake_backends(monkeypatch, capsys):
    class FakeSTT:
        def __init__(self):
            self.lines = iter(["état du poste", "", "quitter"])
        def listen(self):
            return next(self.lines)
    said = []
    class FakeTTS:
        def say(self, text):
            said.append(text)
    io = VoiceIO(FakeSTT(), FakeTTS())
    monkeypatch.setattr("poste_vocal.cli.build_io", lambda *a, **k: io)
    assert main(["ecoute"]) == 0
    assert any("Poste en service" in s for s in said)
    assert any("rien entendu" in s for s in said)
