#!/usr/bin/env python3
"""Tableaux et figures à partir des campagnes.

  python analyse.py                      # lit resultats/, écrit figures/ et tableaux/
  python analyse.py --langue en          # figures en anglais (papier)
  python analyse.py --cote oem --sortie oem   # un seul côté (idem avec tcu)

Un point = la moyenne d'une répétition. Intervalles : bootstrap à 95 % sur les répétitions.
"""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FixedLocator, NullLocator

MIB = 1024 * 1024
SEUIL = 0.05       # en dessous de 5 % d'écart, on parle d'équivalence pratique
COULEUR = {"gcm": "#0072B2", "ccm": "#D55E00"}
PHASES = {"aes": "#0072B2", "sha256": "#E69F00", "assemblage": "#8C8C8C"}
HACHURE = {"aes": "", "sha256": "///", "assemblage": "..."}
STYLE_STRAT = {"decoupe_chiffre": ("#0072B2", "o"), "chiffre_decoupe": ("#D55E00", "s"), "chiffre_flux": ("#009E73", "^")}

T = {"fr": {
    "oem": "OEM : chiffrement", "tcu": "TCU : déchiffrement", "oem2": "OEM : protection", "tcu2": "TCU : ouverture",
    "taille": "Taille du payload (MiB)", "debit": "Débit (MiB/s)", "ratio": "Temps CCM / temps GCM",
    "egal": "même vitesse", "temps": "Temps par MiB (ms)", "aes": "AES", "sha256": "SHA-256", "assemblage": "Assemblage",
    "decoupe_chiffre": "Découper puis chiffrer", "chiffre_decoupe": "Chiffrer puis découper", "chiffre_flux": "Chiffrer puis découper, en flux",
    "memoire": "Mémoire ajoutée (MiB)", "premier": "Délai avant le premier clair (ms)", "delta": "0.36",
    "ic": "Intervalles : bootstrap 95 % sur {n} répétitions", "mem": "Mémoire de pointe", "att": "Attente"},
    "en": {
    "oem": "OEM: encryption", "tcu": "TCU: decryption", "oem2": "OEM: protect", "tcu2": "TCU: open",
    "taille": "Payload size (MiB)", "debit": "Throughput (MiB/s)", "ratio": "CCM time / GCM time",
    "egal": "same speed", "temps": "Time per MiB (ms)", "aes": "AES", "sha256": "SHA-256", "assemblage": "Reassembly",
    "decoupe_chiffre": "Chunk then encrypt", "chiffre_decoupe": "Encrypt then chunk", "chiffre_flux": "Encrypt then chunk, streaming",
    "memoire": "Added memory (MiB)", "premier": "Time to first plaintext (ms)", "delta": "0.36",
    "ic": "Intervals: 95 % bootstrap over {n} repetitions", "mem": "Peak memory", "att": "Waiting time"}}


def charger(racine):
    d, campagnes = {}, {}
    for f in sorted(racine.glob("*/*/campagne.json")):
        c = json.loads(f.read_text())
        cle = (c["experience"], c["role"])
        campagnes[cle] = c
        for r in sorted(f.parent.glob("*/*/run_*.json")):
            x, p = json.loads(r.read_text()), None
            p = x["condition"]
            d.setdefault(cle + (r.parents[1].name, p["cle_bits"], p["mode"], p["strategie"], p["chunk"], p["taille"]), []).append(x)
    return d, campagnes


def ic(f, *series, n=5000):
    """Estimation et IC à 95 % de f(moyennes), en rééchantillonnant les répétitions."""
    g = np.random.default_rng(0)
    m = [np.asarray(s, float)[g.integers(0, len(s), (n, len(s)))].mean(axis=1) for s in series]
    bas, haut = np.percentile(f(*m), [2.5, 97.5])
    return float(f(*[np.mean(s) for s in series])), float(bas), float(haut)


def latence(runs):
    return [np.mean(r["latences_ms"]) for r in runs]


def nom_taille(t, L):
    return L["delta"] if t == 379200 else f"{t / MIB:g}"


def fr(x, chiffres=2):
    return f"{x:.{chiffres}f}".replace(".", ",")


# ------------------------------------------------------------------ tableaux
def tableaux(d, camp, sortie):
    sortie.mkdir(parents=True, exist_ok=True)
    champs = ["experience", "role", "cle_bits", "mode", "strategie", "chunk_KiB", "payload_octets", "repetitions",
              "latence_ms", "ic95_bas", "ic95_haut", "ecart_type_ms", "cpu_ms_par_appel", "debit_MiB_s",
              "octets_ajoutes", "memoire_ajoutee_MiB", "premier_octet_ms"]
    with (sortie / "resume.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, champs)
        w.writeheader()
        for (e, r, mes, b, m, s, c, t), runs in sorted(d.items()):
            if mes != "temps":
                continue
            v = latence(runs)
            moy, bas, haut = ic(lambda x: x, v)
            mem = d.get((e, r, "memoire", b, m, s, c, t), [])
            w.writerow(dict(zip(champs, [e, r, b, m, s, c // 1024, t, len(v), moy, bas, haut,
                                         np.std(v, ddof=1) if len(v) > 1 else "", np.mean([x["cpu_ms_par_appel"] for x in runs]),
                                         t / MIB / (moy / 1e3), runs[0]["octets_diffuses"] - t,
                                         np.mean([x["rss_ajoute_MiB"] for x in mem]) if mem else "",
                                         np.mean([x["premier_octet_ms"] for x in mem]) if mem else ""])))

    def verdict(r, bas, haut, a, b):
        if bas > 1 + SEUIL:
            return f"{a} plus lent"
        if haut < 1 - SEUIL:
            return f"{a} plus rapide"
        return "équivalent (moins de 5 %)" if bas >= 1 - SEUIL and haut <= 1 + SEUIL else f"non tranché ({a} / {b})"

    L = ["# Synthèse", ""]
    for (e, r), c in camp.items():
        m = c["machine"]
        L.append(f"- {e} / {r} : {m['cpu']} ({m['noeud']}), {m['openssl_du_benchmark']}, accélérations : {' '.join(m['accelerations']) or 'aucune'}")
    L += ["", "## 1. CCM face à GCM", "", "Rapport = temps CCM / temps GCM. Au-dessus de 1, CCM est plus lent.", "",
          "| Côté | Clé | Chunk (KiB) | Payload (MiB) | GCM (ms) | CCM (ms) | Rapport [IC 95 %] | Lecture |", "|---|---|---|---|---|---|---|---|"]
    ratios = {}
    for (e, r, mes, b, m, s, c, t), runs in sorted(d.items()):
        if (e, mes, m) != ("gcm_ccm", "temps", "ccm") or (e, r, mes, b, "gcm", s, c, t) not in d:
            continue
        g, v = latence(d[(e, r, mes, b, "gcm", s, c, t)]), latence(runs)
        q = ratios[(r, b, c, t)] = ic(lambda x, y: x / y, v, g)
        L.append(f"| {r.upper()} | {b} | {c // 1024} | {fr(t / MIB)} | {fr(np.mean(g))} | {fr(np.mean(v))} | "
                 f"{fr(q[0])} [{fr(q[1])} ; {fr(q[2])}] | {verdict(*q, 'CCM', 'GCM')} |")
    L += ["", "## 2. Ordre découpage / chiffrement", "",
          "Rapport = temps de la stratégie / temps de « découper puis chiffrer » (même mode, même clé).", "",
          "| Côté | Mode | Stratégie | Chunk (KiB) | Payload (MiB) | Temps (ms) | Rapport [IC 95 %] | Mémoire ajoutée (MiB) | Premier octet produit (ms) | Octets ajoutés |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for (e, r, mes, b, m, s, c, t), runs in sorted(d.items(), key=lambda k: (k[0][1], k[0][4], k[0][7], k[0][5] != "decoupe_chiffre", k[0][5])):
        ref = d.get((e, r, mes, b, m, "decoupe_chiffre", c, t))
        if (e, mes) != ("chunking", "temps") or not ref:
            continue
        v, q = latence(runs), ic(lambda x, y: x / y, latence(runs), latence(ref))
        mem = d.get((e, r, "memoire", b, m, s, c, t), [])
        L.append(f"| {r.upper()} | AES-{b}-{m.upper()} | {T['fr'][s]} | {c // 1024} | {fr(t / MIB)} | {fr(np.mean(v))} | "
                 + ("référence" if s == "decoupe_chiffre" else f"{fr(q[0])} [{fr(q[1])} ; {fr(q[2])}]") + " | "
                 + (f"{fr(np.mean([x['rss_ajoute_MiB'] for x in mem]), 1)} | {fr(np.mean([x['premier_octet_ms'] for x in mem]))}" if mem else "- | -")
                 + f" | {runs[0]['octets_diffuses'] - t} |")

    # Contrôle : les deux machines ont-elles bien traité les mêmes octets chiffrés ?
    vus, faux = {}, []
    for (e, r, mes, *reste), runs in d.items():
        for x in runs if mes == "temps" else []:
            k = (e, *reste)
            if vus.setdefault(k, x["empreinte_chiffre"]) != x["empreinte_chiffre"]:
                faux.append(k)
    L += ["", "Contrôle des chiffrés entre machines et répétitions : " + ("ÉCHEC " + str(faux) if faux else "identiques.")]
    (sortie / "synthese.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return ratios


# ------------------------------------------------------------------ figures
def axe_tailles(ax, tailles, L):
    ax.set_xticks(range(len(tailles)), [nom_taille(t, L) for t in tailles])
    ax.set_xlabel(L["taille"])
    ax.set_xlim(-.5, len(tailles) - .5)


def axe_log(ax, axe="y"):
    a = ax.yaxis if axe == "y" else ax.xaxis
    bas, haut = ax.get_ylim()
    reperes = [m * 10.0 ** k for k in range(-4, 8) for m in ((1, 2, 5) if haut / bas < 300 else (1,))]
    a.set_major_locator(FixedLocator([x for x in reperes if bas <= x <= haut]))
    a.set_minor_locator(NullLocator())
    a.set_major_formatter(lambda x, _: f"{x:g}")


def enregistrer(fig, sortie, nom, L, n):
    fig.supxlabel(L["ic"].format(n=n), fontsize=8, color="#6B6B6B")
    for ext in ("png", "pdf"):
        fig.savefig(sortie / f"{nom}.{ext}")
    plt.close(fig)
    print(f"  {sortie / nom}.png / .pdf")


def nb_rep(d, *filtre):
    n = {len(v) for k, v in d.items() if all(x in k for x in filtre)}
    return str(min(n)) if len(n) == 1 else f"{min(n)}-{max(n)}"


def figure_gcm_ccm(d, ratios, sortie, L):
    roles = [r for r in ("oem", "tcu") if any(k[0] == r for k in ratios)]
    for chunk in sorted({k[2] for k in ratios}):
        bits = sorted({k[1] for k in ratios})
        fig, axs = plt.subplots(2, len(roles), figsize=(3.9 * len(roles) + .3, 5.6), squeeze=False, sharex="col")
        for j, r in enumerate(roles):
            tailles = sorted({k[3] for k in ratios if k[0] == r and k[2] == chunk})
            haut, bas = axs[0][j], axs[1][j]
            for i, b in enumerate(bits):
                style = dict(ls="-" if b == 128 else "--", marker="o" if b == 128 else "s", ms=5, lw=1.5, capsize=2,
                             mfc=None if b == 128 else "white")
                dx = (i - (len(bits) - 1) / 2) * .12
                x = np.arange(len(tailles)) + dx
                for m in ("gcm", "ccm"):
                    q = [ic(lambda v, t=t: t / MIB / (v / 1e3), latence(d[("gcm_ccm", r, "temps", b, m, "decoupe_chiffre", chunk, t)])) for t in tailles]
                    y, lo, hi = np.array(q).T
                    haut.errorbar(x, y, [y - lo, hi - y], color=COULEUR[m], label=f"AES-{b}-{m.upper()}", **style)
                y, lo, hi = np.array([ratios[(r, b, chunk, t)] for t in tailles]).T
                bas.errorbar(x, y, [y - lo, hi - y], color="#333333", label=f"AES-{b}", **style)
            haut.set_title(L[r], loc="left")
            haut.set_ylim(0)
            bas.axhline(1, color="#8C8C8C", lw=1, zorder=0)
            bas.set_ylim(0, max(1.3, bas.get_ylim()[1] * 1.08))
            bas.annotate(L["egal"], (len(tailles) - .55, 1), xytext=(0, -3), textcoords="offset points", ha="right", va="top", fontsize=8, color="#6B6B6B")
            axe_tailles(bas, tailles, L)
        axs[0][0].set_ylabel(L["debit"])
        axs[1][0].set_ylabel(L["ratio"])
        h, n = axs[0][0].get_legend_handles_labels()
        fig.legend(h, n, loc="outside upper center", ncols=4)
        enregistrer(fig, sortie, f"1_gcm_ccm_chunk{chunk // 1024}KiB", L, nb_rep(d, "gcm_ccm", "temps"))


def figure_ordre(d, sortie, L):
    cles = [k for k in d if k[0] == "chunking" and k[2] == "temps"]
    roles = [r for r in ("oem", "tcu") if any(k[1] == r for k in cles)]
    for bits, mode, chunk in sorted({(k[3], k[4], k[6]) for k in cles}):
        fig, axs = plt.subplots(1, len(roles), figsize=(4.3 * len(roles) + .3, 4.2), squeeze=False)
        for ax, r in zip(axs[0], roles):
            sel = [k for k in cles if k[1] == r and (k[3], k[4], k[6]) == (bits, mode, chunk)]
            tailles = sorted({k[7] for k in sel})
            strats = [s for s in STYLE_STRAT if any(k[5] == s for k in sel)]
            larg = .8 / len(strats)
            for i, s in enumerate(strats):
                x = np.arange(len(tailles)) + (i - (len(strats) - 1) / 2) * larg
                base = np.zeros(len(tailles))
                runs = [d[("chunking", r, "temps", bits, mode, s, chunk, t)] for t in tailles]
                mib = np.array(tailles) / MIB
                for ph in ("sha256", "aes", "assemblage"):
                    y = np.array([np.mean([q[ph] for x_ in rr for q in x_["phases_ms"]]) for rr in runs]) / mib
                    ax.bar(x, y, larg * .88, bottom=base, color=PHASES[ph], hatch=HACHURE[ph], edgecolor="white", lw=.5,
                           label=L[ph] if i == 0 else None)
                    base += y
                q = np.array([ic(lambda v: v, latence(rr)) for rr in runs]) / mib[:, None]
                ax.errorbar(x, q[:, 0], [q[:, 0] - q[:, 1], q[:, 2] - q[:, 0]], fmt="none", ecolor="black", capsize=2, lw=1)
                for a, h in zip(x, q[:, 2]):
                    ax.annotate("ABC"[i], (a, h), xytext=(0, 2), textcoords="offset points", ha="center", va="bottom", fontsize=8)
            ax.set_ylim(0, ax.get_ylim()[1] * 1.05)
            ax.set_title(L[r + "2"], loc="left")
            axe_tailles(ax, tailles, L)
        axs[0][0].set_ylabel(L["temps"])
        h, n = axs[0][0].get_legend_handles_labels()
        h += [plt.Line2D([], [], ls="")] * 3
        n += [f"{c} : {L[s]}" if L is T["fr"] else f"{c}: {L[s]}" for c, s in zip("ABC", STYLE_STRAT)][:3 if mode == "gcm" and "tcu" in roles else 2]
        fig.legend(h[:len(n)], n, loc="outside upper center", ncols=2)
        enregistrer(fig, sortie, f"2_ordre_aes{bits}{mode}_chunk{chunk // 1024}KiB", L, nb_rep(d, "chunking", "temps"))


def figure_memoire(d, sortie, L):
    cles = [k for k in d if k[:3] == ("chunking", "tcu", "memoire")]
    for bits, chunk in sorted({(k[3], k[6]) for k in cles}):
        fig, axs = plt.subplots(1, 2, figsize=(8.3, 4))
        tailles = sorted({k[7] for k in cles if (k[3], k[6]) == (bits, chunk)})
        for i, (s, (coul, mk)) in enumerate(STYLE_STRAT.items()):
            if not all(("chunking", "tcu", "memoire", bits, "gcm", s, chunk, t) in d for t in tailles):
                continue
            for ax, champ in zip(axs, ("rss_ajoute_MiB", "premier_octet_ms")):
                # plancher de 0,01 MiB : 0 n'existe pas sur une échelle logarithmique
                q = np.array([ic(lambda v: v, [max(x[champ], .01) for x in d[("chunking", "tcu", "memoire", bits, "gcm", s, chunk, t)]]) for t in tailles])
                ax.errorbar(np.arange(len(tailles)) + (i - 1) * .1, q[:, 0], [q[:, 0] - q[:, 1], q[:, 2] - q[:, 0]],
                            color=coul, marker=mk, ms=5, lw=1.5, capsize=2, label=L[s])
        for ax, y, titre in zip(axs, ("memoire", "premier"), ("mem", "att")):
            ax.set_yscale("log")
            axe_log(ax)
            ax.set_ylabel(L[y])
            ax.set_title(f"TCU, AES-{bits}-GCM" + (" : " if L is T["fr"] else ": ") + L[titre].lower(), loc="left")
            axe_tailles(ax, tailles, L)
        fig.legend(*axs[0].get_legend_handles_labels(), loc="outside upper center", ncols=3)
        enregistrer(fig, sortie, f"3_memoire_tcu_aes{bits}_chunk{chunk // 1024}KiB", L, nb_rep(d, "chunking", "memoire"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--resultats", type=Path, default=Path("resultats"))
    ap.add_argument("--sortie", type=Path, default=Path("."))
    ap.add_argument("--langue", choices=["fr", "en"], default="fr")
    ap.add_argument("--cote", choices=["oem", "tcu"], help="ne garder qu'un côté (défaut : les deux)")
    a = ap.parse_args()
    d, camp = charger(a.resultats)
    if a.cote:
        d = {k: v for k, v in d.items() if k[1] == a.cote}
        camp = {k: v for k, v in camp.items() if k[1] == a.cote}
    if not d:
        raise SystemExit(f"Aucun résultat dans {a.resultats}/" + (f" pour le côté {a.cote}" if a.cote else ""))
    plt.rcParams.update({"font.size": 10, "axes.titlesize": 10, "axes.labelsize": 10, "legend.fontsize": 9, "xtick.labelsize": 9,
                         "ytick.labelsize": 9, "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
                         "savefig.dpi": 300, "savefig.bbox": "tight", "pdf.fonttype": 42, "figure.constrained_layout.use": True})
    ratios = tableaux(d, camp, a.sortie / "tableaux")
    print(f"  {a.sortie / 'tableaux'}/resume.csv, synthese.md")
    figs = a.sortie / "figures"
    figs.mkdir(parents=True, exist_ok=True)
    L = T[a.langue]
    if ratios:
        figure_gcm_ccm(d, ratios, figs, L)
    figure_ordre(d, figs, L)
    figure_memoire(d, figs, L)


if __name__ == "__main__":
    main()
