"""Régénère les figures et le transcript de démo à partir de vraies exécutions du projet.

    python scripts/make_figures.py
"""
import json
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from poste_vocal.intents import classify                      # noqa: E402
from poste_vocal.scenarios import SCENARIOS, run               # noqa: E402
from poste_vocal.simulator import Fault, idmt_time              # noqa: E402

FIG = ROOT / "docs" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": 0.3})


def trip_time(r, dev, code):
    for a in r.sub.alarms:
        if a.device == dev and a.code == code and a.level == "trip":
            return a.t
    return None


def fig_phase_fault():
    r = run("defaut_phase_d2")
    tr = r.tr
    t = np.array(tr.t)
    t_fault = r.tr.markers[0][0]
    t_trip = trip_time(r, "D2", "51")
    f = r.sub.feeders[2]
    i_f = r.sub.fault_current(Fault(2, "ph-ph", 25.0))
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    ax[0].plot(t, tr.i[2], label="D2")
    ax[0].plot(t, tr.i[3], label="D3", alpha=0.6)
    ax[0].axhline(f.is_51, color="orange", ls="--", label=f"seuil 51 = {f.is_51:.0f} A")
    ax[0].axhline(f.i_50, color="red", ls=":", label=f"seuil 50 = {f.i_50:.0f} A")
    ax[0].axvline(t_fault, color="k", lw=0.8)
    ax[0].axvline(t_trip, color="k", lw=0.8)
    ax[0].annotate(f"défaut\nt = {t_fault:.1f} s", (t_fault, 600), ha="right")
    ax[0].annotate(f"déclenchement 51\nt = {t_trip:.2f} s", (t_trip, 1300), ha="left")
    ax[0].set(xlabel="temps (s)", ylabel="courant (A)", title="Défaut biphasé à 25 km sur D2")
    ax[0].legend(loc="upper left")
    x = np.logspace(np.log10(1.05), 2, 200)
    ax[1].loglog(x * f.is_51, [idmt_time(v, f.tms) for v in x], label=f"SI, TMS {f.tms}")
    ax[1].plot([i_f], [t_trip - t_fault], "ro", label=f"simulé : {i_f:.0f} A, {t_trip - t_fault:.2f} s")
    ax[1].axvline(f.i_50, color="red", ls=":")
    ax[1].set(xlabel="courant (A)", ylabel="temps de déclenchement (s)", title="Courbe 51 du départ 2")
    ax[1].legend()
    fig.tight_layout()
    fig.savefig(FIG / "defaut_phase_d2.png", dpi=140)
    plt.close(fig)
    return {"i_f": i_f, "t_trip": t_trip - t_fault, "theory": idmt_time(i_f / f.is_51, f.tms)}


def fig_overload():
    r = run("surcharge_d3")
    tr = r.tr
    t = np.array(tr.t)
    f = r.sub.feeders[3]
    t0 = tr.markers[0][0]
    t_alarm = next(a.t for a in r.sub.alarms if a.code == "49" and a.device == "D3")
    t_trip = trip_time(r, "D3", "51")
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(t, tr.i[3], label="D3")
    ax.axhline(f.in_a, color="green", ls="--", label=f"In = {f.in_a:.0f} A")
    ax.axhline(f.is_51, color="orange", ls="--", label=f"seuil 51 = {f.is_51:.0f} A")
    for tt, txt in [(t0, f"surcharge x2,2 (t = {t0:.1f} s), alarme 49 à {t_alarm:.1f} s"), (t_trip, f"déclenchement 51 (t = {t_trip:.1f} s)")]:
        ax.axvline(tt, color="k", lw=0.7)
        ax.annotate(txt, (tt, 20), rotation=90, va="bottom", ha="right")
    ax.set(xlabel="temps (s)", ylabel="courant (A)", title="Surcharge du départ 3")
    ax.legend(loc="upper left")
    fig.tight_layout()
    fig.savefig(FIG / "surcharge_d3.png", dpi=140)
    plt.close(fig)
    return {"t0": t0, "t_alarm": t_alarm, "t_trip": t_trip}


def fig_ag():
    r = run("blackout_jdb")
    tr = r.tr
    t = np.array(tr.t)
    fig, ax = plt.subplots(2, 1, figsize=(8, 5), sharex=True)
    ax[0].plot(t, tr.v_bus, color="tab:purple")
    ax[0].set(ylabel="tension JdB (kV)", title="Défaut jeu de barres, blackout puis réarmement")
    for n in range(1, 6):
        ax[1].plot(t, tr.i[n], label=f"D{n}")
    ax[1].set(xlabel="temps (s)", ylabel="courant (A)")
    ax[1].legend(ncol=5, loc="upper right")
    for tt, txt in r.tr.markers:
        for a in ax:
            a.axvline(tt, color="k", lw=0.7)
        ax[0].annotate(txt, (tt, 1), rotation=90, ha="right", va="bottom")
    fig.tight_layout()
    fig.savefig(FIG / "blackout_jdb.png", dpi=140)
    plt.close(fig)


def fig_intents():
    out = {}
    for name in ("utterances.json", "utterances_heldout.json"):
        rows = json.loads((ROOT / "tests" / name).read_text(encoding="utf-8"))
        per = {}
        for row in rows:
            ok = classify(row["text"]).name == row["intent"]
            a, b = per.get(row["intent"], (0, 0))
            per[row["intent"]] = (a + ok, b + 1)
        out[name] = (per, sum(a for a, _ in per.values()), len(rows))
    intents = sorted(out["utterances.json"][0])
    x = np.arange(len(intents))
    fig, ax = plt.subplots(figsize=(10, 4))
    for k, (name, lab) in enumerate([("utterances.json", "jeu de mise au point"), ("utterances_heldout.json", "jeu écrit après coup")]):
        per, ok, n = out[name]
        vals = [100 * per[i][0] / per[i][1] if i in per else np.nan for i in intents]
        ax.bar(x + (k - 0.5) * 0.4, vals, 0.4, label=f"{lab} ({ok}/{n})")
    ax.set_xticks(x)
    ax.set_xticklabels(intents, rotation=40, ha="right")
    ax.set(ylabel="phrases bien classées (%)", ylim=(0, 105), title="Reconnaissance d'intentions par catégorie")
    ax.legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(FIG / "intentions.png", dpi=140)
    plt.close(fig)
    return {k: (v[1], v[2]) for k, v in out.items()}


def transcripts():
    lines = []
    for name in sorted(SCENARIOS):
        r = run(name)
        lines.append(f"=== {name}")
        for t, who, text in r.tr.transcript:
            lines.append(f"[{t:6.1f}s] {who:>9}: {text}")
        lines.append("")
    (ROOT / "docs" / "demo_transcript.txt").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    res = {"phase": fig_phase_fault(), "overload": fig_overload(), "intents": fig_intents()}
    fig_ag()
    transcripts()
    (ROOT / "docs" / "results.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))
