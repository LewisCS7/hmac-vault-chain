"""Chiffrement du coffre et stockage hors chaîne adressé par contenu."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def sha256_hex(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def encrypt(key: bytes, plaintext: bytes, aad: bytes = b"") -> bytes:
    """AES-256-GCM ; le nonce de 12 octets est placé en tête du message chiffré."""
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, plaintext, aad)


def decrypt(key: bytes, blob: bytes, aad: bytes = b"") -> bytes:
    return AESGCM(key).decrypt(blob[:12], blob[12:], aad)


class LocalCAS:
    """Stockage local adressé par contenu : CID = SHA-256 du contenu.

    Sert aux expériences ; il se comporte comme IPFS vis-à-vis de l'architecture,
    et un attaquant peut y écrire, ce qui permet de simuler les altérations.
    """

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, data: bytes) -> str:
        cid = sha256_hex(data)
        (self.root / cid).write_bytes(data)
        return cid

    def get(self, cid: str) -> bytes:
        return (self.root / cid).read_bytes()

    def overwrite(self, cid: str, data: bytes) -> None:
        """Simule un attaquant qui remplace le contenu sans changer son adresse."""
        (self.root / cid).write_bytes(data)


class IPFSStore:
    """Client minimal de l'API HTTP d'un nœud IPFS Kubo (par défaut 127.0.0.1:5001)."""

    def __init__(self, api: str = "http://127.0.0.1:5001/api/v0"):
        import requests  # importé seulement si IPFS est utilisé
        self._rq = requests
        self.api = api.rstrip("/")

    def put(self, data: bytes) -> str:
        r = self._rq.post(f"{self.api}/add", files={"file": data}, params={"pin": "true"}, timeout=30)
        r.raise_for_status()
        return r.json()["Hash"]

    def get(self, cid: str) -> bytes:
        r = self._rq.post(f"{self.api}/cat", params={"arg": cid}, timeout=30)
        r.raise_for_status()
        return r.content
