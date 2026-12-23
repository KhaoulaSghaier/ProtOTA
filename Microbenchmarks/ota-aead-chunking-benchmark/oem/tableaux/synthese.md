# Synthèse

- chunking / oem : Intel(R) Xeon(R) Gold 5122 CPU @ 3.60GHz (f1894df48ea7), OpenSSL 4.0.3 29 Sep 2026, accélérations : aes avx avx2 avx512f pclmulqdq
- gcm_ccm / oem : Intel(R) Xeon(R) Gold 5122 CPU @ 3.60GHz (f1894df48ea7), OpenSSL 4.0.3 29 Sep 2026, accélérations : aes avx avx2 avx512f pclmulqdq

## 1. CCM face à GCM

Rapport = temps CCM / temps GCM. Au-dessus de 1, CCM est plus lent.

| Côté | Clé | Chunk (KiB) | Payload (MiB) | GCM (ms) | CCM (ms) | Rapport [IC 95 %] | Lecture |
|---|---|---|---|---|---|---|---|
| OEM | 128 | 64 | 0,36 | 0,15 | 0,33 | 2,24 [2,07 ; 2,44] | CCM plus lent |
| OEM | 128 | 64 | 4,00 | 1,85 | 3,90 | 2,11 [1,97 ; 2,26] | CCM plus lent |
| OEM | 128 | 64 | 16,00 | 7,30 | 15,62 | 2,14 [2,02 ; 2,27] | CCM plus lent |
| OEM | 128 | 64 | 64,00 | 57,68 | 87,59 | 1,52 [1,46 ; 1,58] | CCM plus lent |
| OEM | 128 | 64 | 200,00 | 181,06 | 278,08 | 1,54 [1,48 ; 1,60] | CCM plus lent |
| OEM | 256 | 64 | 0,36 | 0,16 | 0,44 | 2,68 [2,50 ; 2,88] | CCM plus lent |
| OEM | 256 | 64 | 4,00 | 2,07 | 4,99 | 2,41 [2,31 ; 2,53] | CCM plus lent |
| OEM | 256 | 64 | 16,00 | 8,02 | 20,26 | 2,53 [2,41 ; 2,64] | CCM plus lent |
| OEM | 256 | 64 | 64,00 | 58,59 | 106,16 | 1,81 [1,75 ; 1,88] | CCM plus lent |
| OEM | 256 | 64 | 200,00 | 183,46 | 333,27 | 1,82 [1,75 ; 1,88] | CCM plus lent |

## 2. Ordre découpage / chiffrement

Rapport = temps de la stratégie / temps de « découper puis chiffrer » (même mode, même clé).

| Côté | Mode | Stratégie | Chunk (KiB) | Payload (MiB) | Temps (ms) | Rapport [IC 95 %] | Mémoire ajoutée (MiB) | Premier octet produit (ms) | Octets ajoutés |
|---|---|---|---|---|---|---|---|---|---|
| OEM | AES-128-CCM | Découper puis chiffrer | 64 | 0,36 | 1,40 | référence | 0,0 | 0,30 | 96 |
| OEM | AES-128-CCM | Chiffrer puis découper | 64 | 0,36 | 1,26 | 0,90 [0,81 ; 0,99] | 1,4 | 0,87 | 16 |
| OEM | AES-128-CCM | Découper puis chiffrer | 64 | 4,00 | 15,45 | référence | 0,0 | 0,32 | 1024 |
| OEM | AES-128-CCM | Chiffrer puis découper | 64 | 4,00 | 14,16 | 0,92 [0,84 ; 1,01] | 9,2 | 7,67 | 16 |
| OEM | AES-128-CCM | Découper puis chiffrer | 64 | 16,00 | 63,98 | référence | 0,0 | 0,30 | 4096 |
| OEM | AES-128-CCM | Chiffrer puis découper | 64 | 16,00 | 60,56 | 0,95 [0,87 ; 1,03] | 33,1 | 29,71 | 16 |
| OEM | AES-128-CCM | Découper puis chiffrer | 64 | 64,00 | 266,43 | référence | 0,0 | 0,29 | 16384 |
| OEM | AES-128-CCM | Chiffrer puis découper | 64 | 64,00 | 276,45 | 1,04 [0,96 ; 1,12] | 128,9 | 116,00 | 16 |
| OEM | AES-128-CCM | Découper puis chiffrer | 64 | 200,00 | 842,67 | référence | 0,0 | 0,33 | 51200 |
| OEM | AES-128-CCM | Chiffrer puis découper | 64 | 200,00 | 847,76 | 1,01 [0,94 ; 1,07] | 401,3 | 372,66 | 16 |
| OEM | AES-128-GCM | Découper puis chiffrer | 64 | 0,36 | 1,16 | référence | 0,0 | 0,24 | 96 |
| OEM | AES-128-GCM | Chiffrer puis découper | 64 | 0,36 | 1,12 | 0,97 [0,85 ; 1,10] | 1,4 | 0,58 | 16 |
| OEM | AES-128-GCM | Découper puis chiffrer | 64 | 4,00 | 13,49 | référence | 0,0 | 0,28 | 1024 |
| OEM | AES-128-GCM | Chiffrer puis découper | 64 | 4,00 | 12,42 | 0,92 [0,81 ; 1,05] | 9,1 | 5,94 | 16 |
| OEM | AES-128-GCM | Découper puis chiffrer | 64 | 16,00 | 54,57 | référence | 0,0 | 0,24 | 4096 |
| OEM | AES-128-GCM | Chiffrer puis découper | 64 | 16,00 | 51,13 | 0,94 [0,84 ; 1,06] | 33,1 | 20,13 | 16 |
| OEM | AES-128-GCM | Découper puis chiffrer | 64 | 64,00 | 228,29 | référence | 0,0 | 0,24 | 16384 |
| OEM | AES-128-GCM | Chiffrer puis découper | 64 | 64,00 | 230,77 | 1,01 [0,93 ; 1,10] | 129,0 | 89,66 | 16 |
| OEM | AES-128-GCM | Découper puis chiffrer | 64 | 200,00 | 766,59 | référence | 0,0 | 0,25 | 51200 |
| OEM | AES-128-GCM | Chiffrer puis découper | 64 | 200,00 | 709,22 | 0,93 [0,86 ; 1,00] | 401,3 | 270,38 | 16 |

Contrôle des chiffrés entre machines et répétitions : identiques.
