"""Registre (blockchain) : registre des gabarits, révocation et journal d'audit.

* LocalLedger : simulation pour les expériences. Chaque transaction est un bloc chaîné par
  SHA-256 et doit être approuvée par toutes les organisations exigées, comme la règle
  d'approbation de Fabric. Il reproduit le comportement des chaincodes Go de `chaincode/`.
* FabricLedger : appelle le réseau Fabric réel via la commande `peer chaincode`.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence


class EndorsementError(Exception):
    pass


class LedgerError(Exception):
    pass


@dataclass
class TemplateRecord:
    user_id: str
    h_vault: str
    cid: str
    h_secret: str
    version: int
    revoked: bool = False


class LocalLedger:
    def __init__(self, organizations: Sequence[str] = ("Org1", "Org2")):
        self.orgs = tuple(organizations)
        self.blocks: List[dict] = []
        self.templates: Dict[str, TemplateRecord] = {}
        self.audit: List[dict] = []

    # --- mécanique de chaîne -------------------------------------------------
    def _commit(self, tx: dict, endorsers: Sequence[str]) -> dict:
        missing = set(self.orgs) - set(endorsers)
        if missing:
            raise EndorsementError(f"Approbation manquante : {sorted(missing)}")
        prev = self.blocks[-1]["hash"] if self.blocks else "0" * 64
        body = {"n": len(self.blocks), "prev": prev, "ts": time.time(), "tx": tx}
        body["hash"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        self.blocks.append(body)
        return body

    def verify_chain(self) -> bool:
        prev = "0" * 64
        for b in self.blocks:
            body = {k: v for k, v in b.items() if k != "hash"}
            if b["prev"] != prev or hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest() != b["hash"]:
                return False
            prev = b["hash"]
        return True

    # --- registre des gabarits ------------------------------------------------
    def register_template(self, user_id: str, h_vault: str, cid: str, h_secret: str,
                          endorsers: Sequence[str]) -> TemplateRecord:
        cur = self.templates.get(user_id)
        if cur and not cur.revoked:
            raise LedgerError("Un gabarit actif existe déjà : révoquez-le d'abord.")
        rec = TemplateRecord(user_id, h_vault, cid, h_secret, (cur.version + 1) if cur else 1)
        self._commit({"op": "EnregistrerGabarit", **rec.__dict__}, endorsers)
        self.templates[user_id] = rec
        return rec

    def get_template(self, user_id: str) -> Optional[TemplateRecord]:
        return self.templates.get(user_id)

    # --- révocation -------------------------------------------------------------
    def revoke(self, user_id: str, reason: str, endorsers: Sequence[str]) -> None:
        rec = self.templates.get(user_id)
        if rec is None or rec.revoked:
            raise LedgerError("Aucun gabarit actif à révoquer.")
        self._commit({"op": "Revoquer", "user_id": user_id, "version": rec.version, "reason": reason}, endorsers)
        rec.revoked = True

    # --- journal d'audit --------------------------------------------------------
    def log_decision(self, entry: dict, endorsers: Sequence[str]) -> dict:
        blk = self._commit({"op": "InscrireDecision", **entry}, endorsers)
        self.audit.append(blk)
        return blk


class FabricLedger:
    """Appels au réseau Fabric par la CLI `peer` (variables CORE_PEER_* déjà configurées).

    Les noms de fonctions correspondent aux chaincodes de `chaincode/`.
    """

    def __init__(self, channel: str = "biochannel", chaincode: str = "hvc",
                 orderer: str = "localhost:7050", extra_args: Sequence[str] = ()):
        self.channel, self.cc, self.orderer, self.extra = channel, chaincode, orderer, list(extra_args)

    def _invoke(self, fn: str, *args: str) -> str:
        call = json.dumps({"function": fn, "Args": list(args)})
        cmd = ["peer", "chaincode", "invoke", "-o", self.orderer, "-C", self.channel,
               "-n", self.cc, "-c", call, "--waitForEvent", *self.extra]
        return subprocess.run(cmd, check=True, capture_output=True, text=True).stderr

    def _query(self, fn: str, *args: str) -> str:
        call = json.dumps({"function": fn, "Args": list(args)})
        cmd = ["peer", "chaincode", "query", "-C", self.channel, "-n", self.cc, "-c", call]
        return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout

    def register_template(self, user_id, h_vault, cid, h_secret, endorsers=()):
        return self._invoke("RegistreContract:EnregistrerGabarit", user_id, h_vault, cid, h_secret)

    def get_template(self, user_id) -> Optional[TemplateRecord]:
        out = self._query("RegistreContract:LireGabarit", user_id).strip()
        if not out:
            return None
        d = json.loads(out)
        return TemplateRecord(d["userId"], d["hVault"], d["cid"], d["hSecret"], d["version"], d["revoked"])

    def revoke(self, user_id, reason, endorsers=()):
        return self._invoke("RevocationContract:Revoquer", user_id, reason)

    def log_decision(self, entry: dict, endorsers=()):
        return self._invoke("AuditContract:InscrireDecision", json.dumps(entry, sort_keys=True))
