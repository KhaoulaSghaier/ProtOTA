#!/usr/bin/env python3
"""Opérations mesurées : AES-GCM / AES-CCM, et ordre découpage / chiffrement.

Mêmes conventions que OTA_Benchmark et ProtOTA :
  - nonce d'un chunk = préfixe (4 o) || numéro du chunk (8 o)
  - AAD = campagne || version || numéro || nombre de chunks
  - liste plate : e_i = SHA-256(0x03 || chunk_i), digest = SHA-256(0x04 || e_0 || ...)

Trois stratégies :
  decoupe_chiffre  découper PUIS chiffrer : un nonce et un tag par chunk (ProtOTA actuel)
  chiffre_decoupe  chiffrer tout le payload PUIS découper le chiffré : un seul tag
  chiffre_flux     mêmes octets que chiffre_decoupe, mais le TCU déchiffre au fil de l'eau
                   (GCM seulement : l'API CCM d'OpenSSL traite le message en un seul appel)

ATTENTION : clés et nonces sont dérivés d'une graine publique pour que l'OEM et le TCU
travaillent sur les mêmes octets sans transfert de fichiers. Banc de test uniquement.
"""
import hashlib
import struct
import time
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESCCM, AESGCM

TAG = 16
KIB, MIB = 1024, 1024 * 1024
STRATEGIES = ("decoupe_chiffre", "chiffre_decoupe", "chiffre_flux")

# CCM code la longueur du message sur 15 - len(nonce) octets. Avec un nonce de 12 octets,
# un message est donc limité à 2^24 - 1 octets (16 MiB - 1). Pour chiffrer le payload ENTIER
# en CCM, le nonce doit descendre à 11 octets (limite : 4 GiB).
NONCE_PAYLOAD_ENTIER = {"gcm": 12, "ccm": 11}


def aead(mode, cle):
    return AESGCM(cle) if mode == "gcm" else AESCCM(cle, tag_length=TAG)


def _derive(texte, n):
    return hashlib.shake_256(b"banc-ota-v1|" + texte.encode()).digest(n)


def payload(taille):
    """Payload incompressible et identique sur toutes les machines (flux AES-CTR)."""
    e = Cipher(algorithms.AES(_derive("payload", 16)), modes.CTR(bytes(16))).encryptor()
    return b"".join(e.update(bytes(min(MIB, taille - i))) for i in range(0, taille, MIB))


@dataclass(frozen=True)
class Parametres:
    mode: str          # gcm | ccm
    cle_bits: int      # 128 | 256
    taille: int        # octets du payload
    chunk: int         # octets d'un chunk
    strategie: str

    def _id(self):
        ordre = "chunks" if self.strategie == "decoupe_chiffre" else "entier"
        return f"{self.mode}|{self.cle_bits}|{self.taille}|{self.chunk}|{ordre}"

    @property
    def cle(self):
        return _derive("cle|" + self._id(), self.cle_bits // 8)

    @property
    def n(self):
        """Nombre de chunks de payload."""
        return -(-self.taille // self.chunk)

    def nonce(self, i):
        return self._prefixe + struct.pack(">Q", i)

    def aad(self, i):
        return self._campagne + struct.pack(">QQQ", 1, i, self.n)

    @property
    def nonce_entier(self):
        return _derive("nonce|" + self._id(), NONCE_PAYLOAD_ENTIER[self.mode])

    @property
    def aad_entier(self):
        return self._campagne + struct.pack(">QQ", 1, self.taille)

    def __post_init__(self):
        object.__setattr__(self, "_prefixe", _derive("prefixe|" + self._id(), 4))
        object.__setattr__(self, "_campagne", _derive("campagne", 16))


# ------------------------------------------------------------------ briques
def decouper(data, taille):
    """Découpage sans copie."""
    mv = memoryview(data)
    return [mv[i:i + taille] for i in range(0, len(data), taille)]


def hacher_chunk(c):
    h = hashlib.sha256(b"\x03")
    h.update(c)
    return h.digest()


def liste_plate(chunks):
    empreintes = [hacher_chunk(c) for c in chunks]
    return empreintes, hashlib.sha256(b"\x04" + b"".join(empreintes)).digest()


def verifier_liste(chunks, empreintes, digest):
    if hashlib.sha256(b"\x04" + b"".join(empreintes)).digest() != digest:
        raise ValueError("liste d'empreintes modifiée")
    if len(chunks) != len(empreintes):
        raise ValueError("nombre de chunks incorrect")
    for i, c in enumerate(chunks):
        if hacher_chunk(c) != empreintes[i]:
            raise ValueError(f"chunk {i} modifié")


def chiffrer_chunks(p, clair):
    a = aead(p.mode, p.cle)
    return [a.encrypt(p.nonce(i), c, p.aad(i)) for i, c in enumerate(decouper(clair, p.chunk))]


def dechiffrer_chunks(p, chunks):
    a = aead(p.mode, p.cle)
    return [a.decrypt(p.nonce(i), c, p.aad(i)) for i, c in enumerate(chunks)]


def chiffrer_entier(p, clair):
    return aead(p.mode, p.cle).encrypt(p.nonce_entier, clair, p.aad_entier)


def dechiffrer_entier(p, chiffre):
    return aead(p.mode, p.cle).decrypt(p.nonce_entier, chiffre, p.aad_entier)


class DechiffreurFlux:
    """GCM au fil de l'eau. Le tag n'est contrôlé qu'à la FIN : avant cela, seul le hash
    signé de chaque chunk protège le clair déjà produit."""

    def __init__(self, p):
        self.d = Cipher(algorithms.AES(p.cle), modes.GCM(p.nonce_entier)).decryptor()
        self.d.authenticate_additional_data(p.aad_entier)
        self.reste, self.tag = p.taille, b""

    def ajouter(self, chunk):
        utile = chunk[:self.reste]
        self.tag += bytes(chunk[self.reste:])      # le tag peut chevaucher deux chunks
        self.reste -= len(utile)
        return self.d.update(utile)

    def finir(self):
        self.d.finalize_with_tag(self.tag)


# ------------------------------------------------------------------ expérience 1 : GCM / CCM
def oem_chiffrement(p, clair):
    return chiffrer_chunks(p, clair), {}


def tcu_dechiffrement(p, recu):
    """Déchiffrement + assemblage, comme decrypt_package() du benchmark v4."""
    return b"".join(dechiffrer_chunks(p, recu["chunks"])), {}


# ------------------------------------------------------------------ expérience 2 : ordre
def oem_protection(p, clair):
    """Chiffrement + découpage + liste d'empreintes, prêt à être signé et diffusé."""
    t0 = time.perf_counter()
    if p.strategie == "decoupe_chiffre":
        chunks = chiffrer_chunks(p, clair)
    else:
        chunks = decouper(chiffrer_entier(p, clair), p.chunk)
    t1 = time.perf_counter()
    empreintes, digest = liste_plate(chunks)
    t2 = time.perf_counter()
    return chunks, {"aes": t1 - t0, "sha256": t2 - t1, "assemblage": 0.0}


def tcu_ouverture(p, recu):
    """Vérification des empreintes, puis déchiffrement -> payload clair d'un seul tenant."""
    t0 = time.perf_counter()
    verifier_liste(recu["chunks"], recu["empreintes"], recu["digest"])
    t1 = time.perf_counter()
    if p.strategie == "chiffre_decoupe":
        chiffre = b"".join(recu["chunks"])
        t2 = time.perf_counter()
        clair = dechiffrer_entier(p, chiffre)
        t3 = time.perf_counter()
        return clair, {"sha256": t1 - t0, "assemblage": t2 - t1, "aes": t3 - t2}
    if p.strategie == "decoupe_chiffre":
        morceaux = dechiffrer_chunks(p, recu["chunks"])
    else:
        d = DechiffreurFlux(p)
        morceaux = [d.ajouter(c) for c in recu["chunks"]]
        d.finir()
    t2 = time.perf_counter()
    clair = b"".join(morceaux)
    t3 = time.perf_counter()
    return clair, {"sha256": t1 - t0, "aes": t2 - t1, "assemblage": t3 - t2}


OPERATIONS = {("gcm_ccm", "oem"): oem_chiffrement, ("gcm_ccm", "tcu"): tcu_dechiffrement,
              ("chunking", "oem"): oem_protection, ("chunking", "tcu"): tcu_ouverture}


def preparer_reception(p, clair):
    """Ce que le TCU a reçu (préparé hors mesure)."""
    chunks = (chiffrer_chunks(p, clair) if p.strategie == "decoupe_chiffre"
              else [bytes(c) for c in decouper(chiffrer_entier(p, clair), p.chunk)])
    empreintes, digest = liste_plate(chunks)
    return {"chunks": chunks, "empreintes": empreintes, "digest": digest}


# ------------------------------------------------------------------ mémoire : fichier -> sortie
def memoire_oem(p, entree, sortie):
    """Lit le clair, écrit le chiffré. Renvoie le délai (s) avant le premier octet produit."""
    t0, premier, empreintes = time.perf_counter(), None, []
    if p.strategie == "decoupe_chiffre":
        a = aead(p.mode, p.cle)
        for i in range(p.n):
            c = a.encrypt(p.nonce(i), entree.read(p.chunk), p.aad(i))
            empreintes.append(hacher_chunk(c))
            sortie.write(c)
            premier = premier or time.perf_counter() - t0
    else:
        for c in decouper(chiffrer_entier(p, entree.read()), p.chunk):
            empreintes.append(hacher_chunk(c))
            sortie.write(c)
            premier = premier or time.perf_counter() - t0
    return premier


def memoire_tcu(p, entree, sortie, empreintes):
    """Lit le chiffré chunk par chunk, vérifie, déchiffre, écrit le clair.
    Renvoie le délai (s) avant le premier octet clair utilisable."""
    t0, premier = time.perf_counter(), None
    pas = p.chunk + (TAG if p.strategie == "decoupe_chiffre" else 0)
    a, flux = aead(p.mode, p.cle), None
    if p.strategie == "chiffre_flux":
        flux = DechiffreurFlux(p)
    # Tampon alloué une seule fois à la bonne taille : la version la plus économe possible
    tampon = bytearray(p.taille + TAG) if p.strategie == "chiffre_decoupe" else None
    pos = 0
    for i, attendu in enumerate(empreintes):
        c = entree.read(pas)
        if hacher_chunk(c) != attendu:
            raise ValueError(f"chunk {i} modifié")
        if tampon is not None:
            tampon[pos:pos + len(c)] = c
            pos += len(c)
            continue
        sortie.write(flux.ajouter(c) if flux else a.decrypt(p.nonce(i), c, p.aad(i)))
        premier = premier or time.perf_counter() - t0
    if flux:
        flux.finir()
    if tampon is not None:
        sortie.write(dechiffrer_entier(p, tampon))
        premier = time.perf_counter() - t0
    return premier
