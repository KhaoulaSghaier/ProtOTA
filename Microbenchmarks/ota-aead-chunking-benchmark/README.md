# Benchmark OTA : GCM ou CCM, et ordre découpage / chiffrement

Deux questions, mesurées côté OEM (serveur Xeon) et côté TCU (i.MX8M Plus) :

1. **AES-GCM ou AES-CCM ?** (`gcm_ccm`)
2. **Découper puis chiffrer, ou chiffrer puis découper ?** (`chunking`)

## Résultats (décembre 2026)

Campagne complète : OEM = Intel Xeon Gold 5122 (Python 3.12 dans Docker), TCU = tcu-12, Gateworks Venice
GW74xx i.MX8M Plus. OpenSSL 4.0.3 et cryptography 50.0.2 des deux côtés, 30 répétitions, chunks de 64 KiB.
Données brutes dans [`resultats/`](resultats/). Figures et tableaux par côté :

- [`oem/`](oem/) : serveur, chiffrement et protection (synthèse : [`oem/tableaux/synthese.md`](oem/tableaux/synthese.md))
- [`tcu/`](tcu/) : tcu-12, déchiffrement, ouverture et mémoire (synthèse : [`tcu/tableaux/synthese.md`](tcu/tableaux/synthese.md))

Les deux machines ont traité exactement les mêmes chiffrés : les empreintes SHA-256 enregistrées des deux côtés
sont identiques (contrôle fait par `python analyse.py` sans `--cote`).

**1. GCM plutôt que CCM.** CCM est plus lent des deux côtés :

| | AES-128 : temps CCM / GCM | AES-256 : temps CCM / GCM |
|---|---|---|
| OEM, chiffrement | 1,5 à 2,2 × | 1,8 à 2,7 × |
| TCU, déchiffrement | 1,9 × (118 contre 225 MiB/s) | 2,1 × |

Sur la TCU, OpenSSL a du code dédié pour GCM (`aes`, `pmull`), pas pour CCM. CCM doit de plus connaître la
longueur du message avant de commencer : pas de déchiffrement en flux possible.

**2. Découper puis chiffrer.** Chiffrer tout puis découper n'est que 4 à 6 % plus rapide sur la TCU. En
échange, la TCU doit garder le payload entier en mémoire avant de vérifier l'unique tag. Pour 200 MiB en
AES-128-GCM sur la TCU :

| Stratégie | Mémoire ajoutée | Premier clair utilisable |
|---|---|---|
| Découper puis chiffrer (ProtOTA) | 0,1 MiB | 0,7 ms |
| Chiffrer puis découper | 400 MiB | 1,3 s, après réception complète |
| Chiffrer puis découper, en flux | 0,25 MiB | 1,5 ms, mais tag vérifié seulement à la fin |

Le seul gain de « chiffrer puis découper » est la taille du paquet : un tag de 16 octets au lieu d'un par chunk
(50 Ko de moins pour 200 MiB).

**Choix retenu pour ProtOTA : AES-128-GCM, découper puis chiffrer, chunks de 64 KiB.**

Côté OEM, environ 75 % du temps sert à la liste SHA-256 : ce Xeon n'a pas d'instructions SHA dédiées. Ce coût
ne dépend ni du mode ni de l'ordre. Hacher chaque chunk ou le payload entier coûte le même temps (écart < 3 %,
mesuré à part). Résultats valables pour OpenSSL logiciel : le moteur matériel CAAM de l'i.MX8 n'a pas été testé.

## Installer (sur chaque machine, Linux)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Lancer

Essai court, pour vérifier que tout marche :

```bash
./lancer.sh tcu --resultats essai/resultats --repetitions 2 --tailles delta 4 --cible-s 0.2
```

Campagne complète, dans `tmux` :

```bash
./lancer.sh oem      # sur le serveur
./lancer.sh tcu      # sur la TCU
```

Le temps restant estimé s'affiche après chaque mesure. Après une coupure, relancer la même commande :
les mesures déjà faites sont gardées.

Avant la campagne, fixer la fréquence du processeur et arrêter les autres charges :

```bash
echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
```

Une seule expérience, ou d'autres tailles de chunk :

```bash
python campagne.py --experience gcm_ccm --role tcu --chunks 4 16 64 256
```

## Analyser

Copier `resultats/` de la TCU et du serveur dans un même dossier `resultats/`, puis :

```bash
python analyse.py                 # --langue en pour des figures en anglais
# Les dossiers oem/ et tcu/ du dépôt viennent de :
#   python analyse.py --cote oem --sortie oem
#   python analyse.py --cote tcu --sortie tcu
```

| Sortie | Contenu |
|---|---|
| `tableaux/synthese.md` | Rapports CCM / GCM et entre stratégies, avec IC 95 % |
| `tableaux/resume.csv` | Toutes les moyennes : latence, CPU, débit, mémoire, octets ajoutés |
| `figures/1_gcm_ccm_*` | Débit de GCM et CCM, et rapport des temps |
| `figures/2_ordre_*` | Temps par MiB de chaque stratégie, réparti entre AES, SHA-256 et assemblage |
| `figures/3_memoire_*` | Mémoire ajoutée et délai avant le premier clair, côté TCU |

## Ce qui est mesuré

| | OEM | TCU |
|---|---|---|
| `gcm_ccm` | Chiffrement chunk par chunk | Déchiffrement chunk par chunk + assemblage |
| `chunking` | Chiffrement + découpage + liste SHA-256 | Vérification SHA-256 + déchiffrement + assemblage |

| Stratégie | Description | Tags |
|---|---|---|
| `decoupe_chiffre` | Découper puis chiffrer chaque chunk (ProtOTA actuel) | 1 par chunk |
| `chiffre_decoupe` | Chiffrer tout le payload, puis découper le chiffré | 1 au total |
| `chiffre_flux` | Mêmes octets, mais déchiffrés au fil de l'eau (TCU, GCM seulement) | 1 au total |

Méthode reprise du benchmark v4 : cœur 0, 30 répétitions, ordre aléatoire, 5 appels de latence puis un lot
d'environ 1 s, un processus neuf par mesure, payloads de 4 / 16 / 64 / 200 MiB, chunks de 64 KiB. S'y ajoute la
taille du vrai delta de ProtOTA (379 200 octets). `gcm_ccm` teste les clés de 128 et 256 bits, `chunking` 128 bits.
La mémoire est mesurée à part (5 répétitions) : lecture d'un fichier, écriture dans `/dev/null`.

## À savoir pour interpréter

- **Le résultat dépend de la bibliothèque.** Sur ARMv8, OpenSSL a du code assembleur dédié pour GCM, mais pas pour
  CCM : il traite CCM bloc par bloc. Sur x86, les deux en ont. Un moteur matériel (CAAM) ou une autre bibliothèque
  peut donner un autre écart. La version d'OpenSSL est enregistrée dans `campagne.json`.
- **CCM et gros payloads.** Avec un nonce de 12 octets, un message CCM reste sous 16 MiB. `chiffre_decoupe` utilise
  donc un nonce de 11 octets en CCM. Les chunks gardent 12 octets.
- **En flux, le tag n'est vérifié qu'à la fin.** Avant cela, seule la liste SHA-256 signée protège le clair produit.
- **Non mesuré :** réseau, écriture en flash, énergie, parallélisme, signature, CP-ABE.
- **Clés et nonces sont dérivés d'une graine publique**, pour que les deux machines traitent les mêmes octets sans
  transfert de fichiers. Ne jamais réutiliser ce code pour protéger de vraies mises à jour.

## Fichiers

`crypto_ota.py` opérations mesurées · `campagne.py` mesures · `analyse.py` tableaux et figures ·
`test_crypto.py` vecteurs officiels, aller-retour et modifications · `lancer.sh` tests + deux expériences
