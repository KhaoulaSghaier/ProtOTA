#!/usr/bin/env python3
"""Campagne de mesure (Linux). Même méthode que le benchmark v4 : un cœur fixé, 30 répétitions,
ordre aléatoire, 5 appels de latence puis un lot d'environ 1 s, un processus neuf par mesure.

  python campagne.py --experience gcm_ccm  --role oem     # sur le serveur
  python campagne.py --experience gcm_ccm  --role tcu     # sur la TCU
  python campagne.py --experience chunking --role oem|tcu

Relancer la même commande reprend là où la campagne s'est arrêtée.
"""
import argparse
import gc
import hashlib
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ICI = Path(__file__).resolve().parent
DELTA = 379200            # vrai delta de ProtOTA (AGL 21.0.1 -> 21.0.2, bsdiff4)
GRAINE = 20261223


# ------------------------------------------------------------------ processus de mesure
def statut(champ):
    for ligne in Path("/proc/self/status").read_text().splitlines():
        if ligne.startswith(champ + ":"):
            return int(ligne.split()[1]) * 1024
    return None


def ouvrier(d):
    os.sched_setaffinity(0, {d["cpu"]})
    import crypto_ota as C
    p = C.Parametres(**d["parametres"])
    if d["mesure"] == "memoire":
        r = ouvrier_memoire(C, p, d)
    else:
        r = ouvrier_temps(C, p, d)
    print(json.dumps(r))


def ouvrier_temps(C, p, d):
    clair = C.payload(p.taille)
    recu = C.preparer_reception(p, clair)
    empreinte = hashlib.sha256(b"".join(recu["chunks"])).hexdigest()
    entree = clair if d["role"] == "oem" else recu
    op = C.OPERATIONS[(d["experience"], d["role"])]

    def controler(sortie):
        if d["role"] == "oem":
            assert hashlib.sha256(b"".join(sortie)).hexdigest() == empreinte, "chiffré inattendu"
        else:
            assert sortie == clair, "clair inattendu"

    r, _ = op(p, entree)                         # échauffement + contrôle du résultat
    controler(r)
    del r
    gc.collect()
    gc.disable()
    latences, phases = [], []
    for _ in range(d["appels_latence"]):
        t = time.perf_counter()
        r, ph = op(p, entree)
        latences.append((time.perf_counter() - t) * 1e3)
        phases.append({k: v * 1e3 for k, v in ph.items()})
        del r
    n = max(1, round(d["cible_s"] / (min(latences) / 1e3)))
    c0, t0 = time.process_time(), time.perf_counter()
    for _ in range(n):
        op(p, entree)                            # résultat libéré aussitôt
    lot, cpu = time.perf_counter() - t0, time.process_time() - c0
    gc.enable()
    controler(op(p, entree)[0])
    return {"latences_ms": latences, "phases_ms": phases, "appels_lot": n,
            "lot_ms_par_appel": lot * 1e3 / n, "cpu_ms_par_appel": cpu * 1e3 / n,
            "octets_diffuses": sum(map(len, recu["chunks"])), "empreinte_chiffre": empreinte}


def ouvrier_memoire(C, p, d):
    """Pic mémoire réel d'un traitement fichier -> /dev/null. Le processus ne prépare rien
    lui-même : le fichier d'entrée a été écrit avant, par un autre processus."""
    dossier = Path(d["donnees"])
    if d["etape"] == "preparer":
        clair = C.payload(p.taille)
        recu = C.preparer_reception(p, clair)
        with (dossier / "entree.bin").open("wb") as f:
            for c in ([clair] if d["role"] == "oem" else recu["chunks"]):
                f.write(c)
        (dossier / "empreintes.json").write_text(json.dumps([e.hex() for e in recu["empreintes"]]))
        return {}
    empreintes = [bytes.fromhex(e) for e in json.loads((dossier / "empreintes.json").read_text())]
    # Un petit essai charge OpenSSL et le code, pour ne compter ensuite que les données
    petit = C.Parametres(p.mode, p.cle_bits, 1000, p.chunk, "decoupe_chiffre")
    C.dechiffrer_chunks(petit, C.chiffrer_chunks(petit, bytes(1000)))
    with (dossier / "entree.bin").open("rb", buffering=0) as e, open(os.devnull, "wb", buffering=0) as s:
        base = statut("VmRSS")
        Path("/proc/self/clear_refs").write_text("5")          # remet le pic VmHWM à zéro
        t0 = time.perf_counter()
        premier = (C.memoire_oem(p, e, s) if d["role"] == "oem"
                   else C.memoire_tcu(p, e, s, empreintes))
        total = time.perf_counter() - t0
        pic = statut("VmHWM")
    return {"rss_base_MiB": base / C.MIB, "rss_pic_MiB": pic / C.MIB,
            "rss_ajoute_MiB": (pic - base) / C.MIB, "premier_octet_ms": premier * 1e3,
            "total_fichier_ms": total * 1e3}


def lancer(d, delai=3600):
    r = subprocess.run([sys.executable, str(ICI / "campagne.py"), "--ouvrier", json.dumps(d)],
                       capture_output=True, text=True, timeout=delai)
    if r.returncode:
        raise SystemExit(f"\nÉCHEC de {d['nom']} :\n{r.stderr}")
    return json.loads(r.stdout)


# ------------------------------------------------------------------ description de la machine
def lire(chemin):
    try:
        return Path(chemin).read_text(errors="replace").strip("\x00\n ")
    except OSError:
        return None


def machine(cpu):
    import cryptography
    from cryptography.hazmat.backends.openssl import backend
    info = lire("/proc/cpuinfo") or ""

    def champ(nom):
        return next((l.split(":", 1)[1].strip() for l in info.splitlines() if l.startswith(nom)), None)
    options = set((champ("flags") or champ("Features") or "").split())
    return {"noeud": platform.node(), "architecture": platform.machine(), "noyau": platform.release(),
            "cpu": champ("model name") or lire("/proc/device-tree/model"),
            "accelerations": sorted(options & {"aes", "pmull", "sha2", "pclmulqdq", "vpclmulqdq", "vaes",
                                                "sha_ni", "avx", "avx2", "avx512f"}),
            "python": platform.python_version(), "cryptography": cryptography.__version__,
            "openssl_du_benchmark": backend.openssl_version_text(),
            "gouverneur": lire(f"/sys/devices/system/cpu/cpu{cpu}/cpufreq/scaling_governor")}


def etat(cpu):
    f = lire(f"/sys/devices/system/cpu/cpu{cpu}/cpufreq/scaling_cur_freq")
    t = lire("/sys/class/thermal/thermal_zone0/temp")
    return {"frequence_MHz": int(f) / 1e3 if f and f.isdigit() else None,
            "temperature_C": int(t) / 1e3 if t and t.lstrip("-").isdigit() else None}


# ------------------------------------------------------------------ campagne
def conditions(a):
    tailles = [DELTA if t == "delta" else int(float(t) * 1024 * 1024) for t in a.tailles]
    if a.experience == "gcm_ccm":
        cas = [(m, c, "decoupe_chiffre") for m in ("gcm", "ccm") for c in a.cles]
    else:
        cas = [(m, c, s) for c in a.cles for m in ("gcm", "ccm") for s in ("decoupe_chiffre", "chiffre_decoupe")]
        if a.role == "tcu":                      # côté OEM, chiffre_flux produit les mêmes octets
            cas += [("gcm", c, "chiffre_flux") for c in a.cles]
    for mode, cle, strat in cas:
        for t in tailles:
            for ch in a.chunks:
                p = {"mode": mode, "cle_bits": cle, "taille": t, "chunk": ch * 1024, "strategie": strat}
                yield f"{strat}_aes{cle}{mode}_{t}o_{ch}KiB", p


def ecrire(chemin, obj):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False))
    tmp.replace(chemin)


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--ouvrier":
        return ouvrier(json.loads(sys.argv[2]))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--experience", choices=["gcm_ccm", "chunking"], required=True)
    ap.add_argument("--role", choices=["oem", "tcu"], required=True)
    ap.add_argument("--resultats", type=Path, default=Path("resultats"))
    ap.add_argument("--tailles", nargs="+", default=["delta", "4", "16", "64", "200"],
                    help="en MiB, ou « delta » (379 200 octets)")
    ap.add_argument("--chunks", nargs="+", type=int, default=[64], help="en KiB")
    ap.add_argument("--cles", nargs="+", type=int, choices=[128, 256], help="défaut : 128 256 (gcm_ccm), 128 (chunking)")
    ap.add_argument("--repetitions", type=int, default=30)
    ap.add_argument("--repetitions-memoire", type=int, default=5)
    ap.add_argument("--appels-latence", type=int, default=5)
    ap.add_argument("--cible-s", type=float, default=1.0, help="durée visée du lot (s)")
    ap.add_argument("--cpu", type=int, default=0)
    a = ap.parse_args()
    a.cles = a.cles or ([128, 256] if a.experience == "gcm_ccm" else [128])
    if not hasattr(os, "sched_setaffinity") or not Path("/proc/self/status").exists():
        raise SystemExit("Linux est nécessaire (cœur fixé et /proc).")
    if a.cpu not in os.sched_getaffinity(0):
        raise SystemExit(f"Le cœur {a.cpu} n'est pas disponible.")
    if max(a.chunks) * 1024 >= 2 ** 24:
        raise SystemExit("Avec un nonce de 12 octets, un chunk CCM doit rester sous 16 MiB.")

    dossier = a.resultats / a.experience / a.role
    code = hashlib.sha256((ICI / "crypto_ota.py").read_bytes() + Path(__file__).read_bytes()).hexdigest()
    fixe = {"experience": a.experience, "role": a.role, "machine": machine(a.cpu), "code_sha256": code,
            "parametres": {"cpu": a.cpu, "appels_latence": a.appels_latence, "cible_s": a.cible_s}}
    f = dossier / "campagne.json"
    if f.exists() and json.loads(f.read_text()) != fixe:
        raise SystemExit(f"{f} vient d'une autre machine, d'un autre code ou d'autres paramètres.\n"
                         "Utiliser un autre dossier : --resultats <nouveau>")
    ecrire(f, fixe)
    m = fixe["machine"]
    print(f"{m['cpu']} | {m['openssl_du_benchmark']} | accélérations : {' '.join(m['accelerations']) or 'aucune'}")
    if m["gouverneur"] not in (None, "performance"):
        print(f"ATTENTION : gouverneur CPU « {m['gouverneur']} ». Mettre « performance » (voir README).")

    cas = list(conditions(a))
    travaux = []
    for rep in range(1, a.repetitions + 1):      # chaque tour passe par toutes les conditions
        tour = [("temps", nom, p, rep) for nom, p in cas]
        if a.experience == "chunking" and rep <= a.repetitions_memoire:
            tour += [("memoire", nom, p, rep) for nom, p in cas]
        random.Random(GRAINE + rep).shuffle(tour)
        travaux += tour
    reste = [t for t in travaux if not (dossier / t[0] / t[1] / f"run_{t[3]:04d}.json").exists()]
    print(f"{len(cas)} conditions, {len(reste)} mesures à faire sur {len(travaux)}", flush=True)

    debut, faits, total = time.monotonic(), 0, sum(t[2]["taille"] + 4e6 for t in reste)
    for mesure, nom, p, rep in reste:
        d = {"mesure": mesure, "nom": nom, "experience": a.experience, "role": a.role, "parametres": p,
             "cpu": a.cpu, "appels_latence": a.appels_latence, "cible_s": a.cible_s}
        avant = etat(a.cpu)
        if mesure == "memoire":
            with tempfile.TemporaryDirectory(dir=dossier) as tmp:
                lancer({**d, "etape": "preparer", "donnees": tmp})
                r = lancer({**d, "etape": "mesurer", "donnees": tmp})
        else:
            r = lancer(d)
        ecrire(dossier / mesure / nom / f"run_{rep:04d}.json",
               {"condition": p, "repetition": rep, "avant": avant, "apres": etat(a.cpu), **r})
        faits += p["taille"] + 4e6
        ecoule = time.monotonic() - debut
        restant = ecoule * (total - faits) / faits / 60
        print(f"[{100 * faits / total:5.1f} %] reste ~{restant:.0f} min | {mesure} {nom} rép. {rep}", flush=True)
    print(f"Terminé. Résultats : {dossier}/")


if __name__ == "__main__":
    main()
