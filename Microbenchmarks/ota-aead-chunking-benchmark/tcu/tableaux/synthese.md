# Synthèse

- chunking / tcu : Gateworks Venice GW74xx i.MX8MP board (tcu-12), OpenSSL 4.0.3 29 Sep 2026, accélérations : aes pmull sha2
- gcm_ccm / tcu : Gateworks Venice GW74xx i.MX8MP board (tcu-12), OpenSSL 4.0.3 29 Sep 2026, accélérations : aes pmull sha2

## 1. CCM face à GCM

Rapport = temps CCM / temps GCM. Au-dessus de 1, CCM est plus lent.

| Côté | Clé | Chunk (KiB) | Payload (MiB) | GCM (ms) | CCM (ms) | Rapport [IC 95 %] | Lecture |
|---|---|---|---|---|---|---|---|
| TCU | 128 | 64 | 0,36 | 1,65 | 3,11 | 1,89 [1,83 ; 1,92] | CCM plus lent |
| TCU | 128 | 64 | 4,00 | 17,55 | 33,18 | 1,89 [1,87 ; 1,91] | CCM plus lent |
| TCU | 128 | 64 | 16,00 | 69,22 | 132,81 | 1,92 [1,90 ; 1,94] | CCM plus lent |
| TCU | 128 | 64 | 64,00 | 289,94 | 543,28 | 1,87 [1,86 ; 1,88] | CCM plus lent |
| TCU | 128 | 64 | 200,00 | 918,45 | 1705,55 | 1,86 [1,85 ; 1,86] | CCM plus lent |
| TCU | 256 | 64 | 0,36 | 1,68 | 3,70 | 2,20 [2,17 ; 2,26] | CCM plus lent |
| TCU | 256 | 64 | 4,00 | 18,21 | 39,00 | 2,14 [2,13 ; 2,15] | CCM plus lent |
| TCU | 256 | 64 | 16,00 | 72,25 | 157,65 | 2,18 [2,16 ; 2,21] | CCM plus lent |
| TCU | 256 | 64 | 64,00 | 300,59 | 639,41 | 2,13 [2,12 ; 2,13] | CCM plus lent |
| TCU | 256 | 64 | 200,00 | 949,98 | 2007,01 | 2,11 [2,11 ; 2,11] | CCM plus lent |

## 2. Ordre découpage / chiffrement

Rapport = temps de la stratégie / temps de « découper puis chiffrer » (même mode, même clé).

| Côté | Mode | Stratégie | Chunk (KiB) | Payload (MiB) | Temps (ms) | Rapport [IC 95 %] | Mémoire ajoutée (MiB) | Premier octet produit (ms) | Octets ajoutés |
|---|---|---|---|---|---|---|---|---|---|
| TCU | AES-128-CCM | Découper puis chiffrer | 64 | 0,36 | 3,85 | référence | 0,1 | 0,91 | 96 |
| TCU | AES-128-CCM | Chiffrer puis découper | 64 | 0,36 | 3,62 | 0,94 [0,93 ; 0,95] | 0,9 | 4,57 | 16 |
| TCU | AES-128-CCM | Découper puis chiffrer | 64 | 4,00 | 41,17 | référence | 0,1 | 0,89 | 1024 |
| TCU | AES-128-CCM | Chiffrer puis découper | 64 | 4,00 | 39,19 | 0,95 [0,94 ; 0,96] | 8,1 | 41,86 | 16 |
| TCU | AES-128-CCM | Découper puis chiffrer | 64 | 16,00 | 165,86 | référence | 0,1 | 0,91 | 4096 |
| TCU | AES-128-CCM | Chiffrer puis découper | 64 | 16,00 | 156,16 | 0,94 [0,93 ; 0,95] | 32,1 | 167,88 | 16 |
| TCU | AES-128-CCM | Découper puis chiffrer | 64 | 64,00 | 664,24 | référence | 0,1 | 0,92 | 16384 |
| TCU | AES-128-CCM | Chiffrer puis découper | 64 | 64,00 | 635,37 | 0,96 [0,95 ; 0,96] | 128,1 | 670,05 | 16 |
| TCU | AES-128-CCM | Découper puis chiffrer | 64 | 200,00 | 2079,65 | référence | 0,1 | 0,89 | 51200 |
| TCU | AES-128-CCM | Chiffrer puis découper | 64 | 200,00 | 1987,75 | 0,96 [0,95 ; 0,96] | 400,1 | 2067,19 | 16 |
| TCU | AES-128-GCM | Découper puis chiffrer | 64 | 0,36 | 2,39 | référence | 0,1 | 0,69 | 96 |
| TCU | AES-128-GCM | Chiffrer puis découper | 64 | 0,36 | 2,26 | 0,95 [0,93 ; 0,96] | 0,9 | 3,22 | 16 |
| TCU | AES-128-GCM | Chiffrer puis découper, en flux | 64 | 0,36 | 1,74 | 0,73 [0,72 ; 0,74] | 0,4 | 1,53 | 16 |
| TCU | AES-128-GCM | Découper puis chiffrer | 64 | 4,00 | 25,68 | référence | 0,1 | 0,77 | 1024 |
| TCU | AES-128-GCM | Chiffrer puis découper | 64 | 4,00 | 24,08 | 0,94 [0,92 ; 0,96] | 8,1 | 27,43 | 16 |
| TCU | AES-128-GCM | Chiffrer puis découper, en flux | 64 | 4,00 | 16,17 | 0,63 [0,62 ; 0,64] | 0,2 | 1,59 | 16 |
| TCU | AES-128-GCM | Découper puis chiffrer | 64 | 16,00 | 102,30 | référence | 0,1 | 0,68 | 4096 |
| TCU | AES-128-GCM | Chiffrer puis découper | 64 | 16,00 | 95,67 | 0,94 [0,92 ; 0,95] | 32,1 | 104,40 | 16 |
| TCU | AES-128-GCM | Chiffrer puis découper, en flux | 64 | 16,00 | 101,01 | 0,99 [0,97 ; 1,01] | 0,3 | 1,51 | 16 |
| TCU | AES-128-GCM | Découper puis chiffrer | 64 | 64,00 | 410,89 | référence | 0,1 | 0,70 | 16384 |
| TCU | AES-128-GCM | Chiffrer puis découper | 64 | 64,00 | 387,86 | 0,94 [0,93 ; 0,95] | 128,1 | 422,66 | 16 |
| TCU | AES-128-GCM | Chiffrer puis découper, en flux | 64 | 64,00 | 406,34 | 0,99 [0,98 ; 1,00] | 0,2 | 1,55 | 16 |
| TCU | AES-128-GCM | Découper puis chiffrer | 64 | 200,00 | 1288,28 | référence | 0,1 | 0,70 | 51200 |
| TCU | AES-128-GCM | Chiffrer puis découper | 64 | 200,00 | 1216,98 | 0,94 [0,94 ; 0,95] | 400,1 | 1292,73 | 16 |
| TCU | AES-128-GCM | Chiffrer puis découper, en flux | 64 | 200,00 | 1270,21 | 0,99 [0,98 ; 0,99] | 0,2 | 1,54 | 16 |

Contrôle des chiffrés entre machines et répétitions : identiques.
