#!/usr/bin/env python3
"""À lancer avant chaque campagne :  python test_crypto.py"""
import io
import unittest

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESCCM, AESGCM

import crypto_ota as C

h = bytes.fromhex


class Tests(unittest.TestCase):
    def test_vecteurs_officiels(self):
        # GCM : McGrew & Viega, cas 2. CCM : NIST SP 800-38C, exemple 3.
        self.assertEqual(AESGCM(bytes(16)).encrypt(bytes(12), bytes(16), None),
                         h("0388dace60b6a392f328c2b971b2fe78ab6e47d42cec13bdf53a67b21257bddf"))
        self.assertEqual(AESCCM(h("404142434445464748494a4b4c4d4e4f"), tag_length=8).encrypt(
            h("101112131415161718191a1b"), bytes(range(0x20, 0x38)), bytes(range(0x14))),
            h("e3b201a9f5b71a7a9b1ceaeccd97e70b6176aad9a4428aa5484392fbc1b09951"))

    def cas(self):
        for strat in C.STRATEGIES:
            for mode in ("gcm", "ccm"):
                if strat == "chiffre_flux" and mode == "ccm":
                    continue
                # tailles choisies pour tomber juste, déborder d'un octet, et couper le tag en deux
                for taille in (1, 4096, 4097, 3 * 4096 - 8, 50000):
                    for bits in (128, 256):
                        yield C.Parametres(mode, bits, taille, 4096, strat)

    def test_aller_retour(self):
        for p in self.cas():
            with self.subTest(p=p):
                clair = C.payload(p.taille)
                recu = C.preparer_reception(p, clair)
                self.assertEqual(C.tcu_ouverture(p, recu)[0], clair)
                self.assertEqual([bytes(c) for c in C.oem_protection(p, clair)[0]], recu["chunks"])
                s = io.BytesIO()
                C.memoire_tcu(p, io.BytesIO(b"".join(recu["chunks"])), s, recu["empreintes"])
                self.assertEqual(s.getvalue(), clair)
                s = io.BytesIO()
                C.memoire_oem(p, io.BytesIO(clair), s)
                self.assertEqual(s.getvalue(), b"".join(recu["chunks"]))

    def test_modification_detectee(self):
        for p in self.cas():
            with self.subTest(p=p):
                recu = C.preparer_reception(p, C.payload(p.taille))
                c = bytearray(recu["chunks"][-1])
                c[0] ^= 1
                recu["chunks"][-1] = bytes(c)
                with self.assertRaises(ValueError):               # par l'empreinte SHA-256
                    C.tcu_ouverture(p, recu)
                recu["empreintes"], recu["digest"] = C.liste_plate(recu["chunks"])
                with self.assertRaises(InvalidTag):               # par le tag AEAD seul
                    C.tcu_ouverture(p, recu)

    def test_limite_ccm(self):
        """Nonce de 12 octets : un message CCM de 16 MiB est refusé."""
        with self.assertRaises(Exception):      # ValueError ou InternalError selon la version
            AESCCM(bytes(16)).encrypt(bytes(12), bytes(2 ** 24), None)
        AESCCM(bytes(16)).encrypt(bytes(11), bytes(2 ** 24), None)      # accepté


if __name__ == "__main__":
    unittest.main()
