"""Dashboard web léger (bibliothèque standard uniquement) : état du poste, alarmes, champ de question."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .assistant import Assistant
from .simulator import Fault, Substation

PAGE = """<!doctype html><meta charset="utf-8"><title>Poste 60/22 kV</title>
<style>body{font-family:sans-serif;margin:1.5rem;max-width:900px}table{border-collapse:collapse;width:100%}
td,th{border:1px solid #bbb;padding:4px 8px;text-align:right}th{background:#eee}.open{color:#b00;font-weight:bold}
.al{color:#a40}#rep{background:#f4f4f4;padding:.6rem;margin-top:.6rem}</style>
<h2>Poste 60/22 kV</h2><div id="hdr"></div>
<table><thead><tr><th>Départ</th><th>État</th><th>I (A)</th><th>% In</th><th>P (MW)</th></tr></thead><tbody id="tb"></tbody></table>
<h3>Alarmes actives</h3><ul id="al"></ul>
<input id="q" size="50" placeholder="ex : quelle est la charge du départ 3 ?"><button onclick="ask()">Demander</button>
<div id="rep"></div>
<script>
async function refresh(){const s=await (await fetch('/api/state')).json();
hdr.textContent=`U jdb ${s.v_bus_kv} kV | f ${s.freq_hz} Hz | transfo ${s.tr_load_mva} MVA, ${s.tr_temp_c} °C | t = ${s.t} s`;
tb.innerHTML=s.feeders.map(f=>`<tr><td style="text-align:left">D${f.num} ${f.name}</td><td class="${f.closed?'':'open'}">${f.closed?'fermé':'OUVERT'}</td><td>${f.i_a}</td><td>${f.load_pct}</td><td>${f.p_mw}</td></tr>`).join('');
al.innerHTML=s.alarms.map(a=>`<li class="al">${a.code} ${a.device} : ${a.message}</li>`).join('')||'<li>aucune</li>';}
async function ask(){const r=await (await fetch('/api/ask?q='+encodeURIComponent(q.value))).json();rep.textContent=r.reponse;refresh();}
refresh();setInterval(refresh,2000);
</script>"""


def make_server(port: int = 8080, sub: Substation | None = None) -> ThreadingHTTPServer:
    sub = sub or Substation()
    bot = Assistant(sub)
    lock = threading.Lock()

    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            with lock:
                if u.path == "/":
                    return self._send(200, PAGE, "text/html; charset=utf-8")
                if u.path == "/api/state":
                    sub.run(2.0)
                    return self._send(200, json.dumps(sub.snapshot()), "application/json")
                if u.path == "/api/ask":
                    q = parse_qs(u.query).get("q", [""])[0]
                    return self._send(200, json.dumps({"question": q, "reponse": bot.handle(q)},
                                                      ensure_ascii=False), "application/json")
                if u.path == "/api/fault":
                    qs = parse_qs(u.query)
                    n = int(qs.get("depart", ["2"])[0])
                    kind = qs.get("type", ["ph-ph"])[0]
                    km = float(qs.get("km", ["3"])[0])
                    sub.inject_fault(Fault(None if kind == "jdb" else n, kind, km))
                    return self._send(200, json.dumps({"ok": True}), "application/json")
            self._send(404, "not found", "text/plain")

        def log_message(self, *a):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), H)


def serve(port: int = 8080):
    srv = make_server(port)
    print(f"Dashboard sur http://127.0.0.1:{port}  (Ctrl+C pour arrêter)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
