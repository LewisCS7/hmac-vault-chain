"""Orchestration : enrôlement et vérification selon l'architecture proposée."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Iterable, Optional, Sequence

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from . import vault as vlt
from .minutiae import Minutia, quantize
from .storage import decrypt, encrypt, sha256_hex


@dataclass
class Config:
    f: int = 24                 # facteur de quantification
    k: int = 8                  # degré du polynôme
    n_chaff: int = 300
    max_genuine: Optional[int] = None


class BiometricSystem:
    """Un client (enrôlement + vérification) relié au stockage hors chaîne et au registre.

    hmac_key : clé K de l'application (en production : dans un TPM ou un HSM).
    enc_key  : clé AES-256 de chiffrement des coffres.
    """

    def __init__(self, hmac_key: bytes, enc_key: bytes, store, ledger, cfg: Config = Config(),
                 endorsers: Sequence[str] = ("Org1", "Org2"), verifier_id: str = "verificateur-1"):
        self.K, self.enc_key, self.store, self.ledger, self.cfg = hmac_key, enc_key, store, ledger, cfg
        self.endorsers = tuple(endorsers)
        self.verifier_id = verifier_id
        self.sign_key = Ed25519PrivateKey.generate()

    def _transform(self, minutiae: Iterable[Minutia]) -> set[int]:
        return vlt.transform_set(self.K, quantize(minutiae, self.cfg.f))

    # --- enrôlement -------------------------------------------------------------
    def enroll(self, user_id: str, minutiae: Iterable[Minutia]):
        v, h_s = vlt.lock(self._transform(minutiae), self.cfg.k, self.cfg.n_chaff, self.cfg.max_genuine)
        v.params = {"f": self.cfg.f}
        blob = encrypt(self.enc_key, vlt.serialize(v), aad=user_id.encode())
        cid = self.store.put(blob)
        return self.ledger.register_template(user_id, sha256_hex(blob), cid, h_s, self.endorsers)

    # --- vérification -----------------------------------------------------------
    def verify(self, user_id: str, minutiae: Iterable[Minutia]) -> dict:
        rec = self.ledger.get_template(user_id)
        if rec is None or rec.revoked:
            return self._decide(user_id, False, "gabarit absent ou révoqué")
        blob = self.store.get(rec.cid)
        if sha256_hex(blob) != rec.h_vault:
            return self._decide(user_id, False, "coffre altéré : H(V) ne correspond pas")
        try:
            v = vlt.deserialize(decrypt(self.enc_key, blob, aad=user_id.encode()))
        except Exception:
            return self._decide(user_id, False, "déchiffrement impossible")
        ok = vlt.unlock(v, self._transform(minutiae), rec.h_secret)
        return self._decide(user_id, ok, "accepté" if ok else "refusé : coffre non déverrouillé", rec.version)

    def _decide(self, user_id: str, accepted: bool, reason: str, version: int = 0) -> dict:
        entry = {"user_id": user_id, "accepted": accepted, "reason": reason, "version": version,
                 "verifier": self.verifier_id, "ts": time.time()}
        payload = json.dumps(entry, sort_keys=True).encode()
        entry["signature"] = self.sign_key.sign(payload).hex()
        self.ledger.log_decision(entry, self.endorsers)
        return entry

    def verify_signature(self, entry: dict) -> bool:
        body = {k: v for k, v in entry.items() if k not in ("signature", "op")}
        try:
            self.sign_key.public_key().verify(bytes.fromhex(entry["signature"]),
                                              json.dumps(body, sort_keys=True).encode())
            return True
        except Exception:
            return False
