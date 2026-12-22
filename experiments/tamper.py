"""Attaques par altération des données stockées : base classique contre blockchain.

Pour chaque attaque, on compte sur N utilisateurs combien d'altérations sont détectées
(ou, pour la substitution, combien d'usurpations réussissent).
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hvc import vault as vlt  # noqa: E402
from hvc.ledger import EndorsementError, LocalLedger  # noqa: E402
from hvc.minutiae import load_xyt  # noqa: E402
from hvc.storage import LocalCAS, decrypt, encrypt, sha256_hex  # noqa: E402
from hvc.system import BiometricSystem, Config  # noqa: E402


def setup(db: Path, n: int, tmp: Path):
    store, ledger = LocalCAS(tmp / "cas"), LocalLedger()
    sysm = BiometricSystem(os.urandom(32), os.urandom(32), store, ledger, Config(f=24, k=8))
    fingers = sorted({int(p.stem.split("_")[0]) for p in db.glob("*_1.xyt")})
    candidates = fingers[:min(n, len(fingers) - 1)]
    users = []
    for i in candidates:
        try:
            sysm.enroll(f"u{i}", load_xyt(db / f"{i}_1.xyt"))
            users.append(i)
        except ValueError:  # trop peu de minuties : enrôlement refusé (FTE), le doigt est ignoré
            pass
    for att in fingers[len(candidates):]:  # attaquant : premier doigt réservé qui peut être verrouillé
        try:
            vlt.lock(sysm._transform(load_xyt(db / f"{att}_1.xyt")), 8, 300)
            return sysm, store, ledger, users, att
        except ValueError:
            continue
    raise RuntimeError("aucun doigt réservé exploitable comme attaquant")


def main(db: Path, n: int):
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        sysm, store, ledger, users, att = setup(db, n, tmp)
        n = len(users)
        attacker = load_xyt(db / f"{att}_1.xyt")  # le doigt de l'attaquant, jamais enrôlé

        # Contrôle : les utilisateurs légitimes sont reconnus avant toute attaque.
        legit = sum(sysm.verify(f"u{i}", load_xyt(db / f"{i}_2.xyt"))["accepted"] for i in users)
        print(f"Référence : {legit}/{n} utilisateurs légitimes acceptés (empreinte 2).")

        # 1. Modification d'un point du coffre hors chaîne.
        det = 0
        for i in users:
            rec = ledger.get_template(f"u{i}")
            blob = store.get(rec.cid)
            v = vlt.deserialize(decrypt(sysm.enc_key, blob, aad=f"u{i}".encode()))
            x, y = v.points[0]
            v.points[0] = (x, (y + 1) % (1 << 61))
            store.overwrite(rec.cid, encrypt(sysm.enc_key, vlt.serialize(v), aad=f"u{i}".encode()))
            r = sysm.verify(f"u{i}", load_xyt(db / f"{i}_2.xyt"))
            det += "altéré" in r["reason"]
            store.overwrite(rec.cid, blob)
        print(f"1. Point du coffre modifié : {det}/{n} altérations détectées.")

        # 2. Substitution : l'attaquant remplace le coffre par le sien.
        #    Base classique : H(s) est stocké à côté du coffre, l'attaquant le remplace aussi.
        classic_success = 0
        for i in users:
            v_att, h_att = vlt.lock(sysm._transform(attacker), 8, 300)
            classic_success += vlt.unlock(v_att, sysm._transform(attacker), h_att)
        #    Blockchain : H(V) et H(s) sont dans le registre, l'attaquant n'écrit que hors chaîne.
        chain_success = 0
        for i in users:
            rec = ledger.get_template(f"u{i}")
            orig = store.get(rec.cid)
            v_att, _ = vlt.lock(sysm._transform(attacker), 8, 300)
            store.overwrite(rec.cid, encrypt(sysm.enc_key, vlt.serialize(v_att), aad=f"u{i}".encode()))
            chain_success += sysm.verify(f"u{i}", attacker)["accepted"]
            store.overwrite(rec.cid, orig)
        print(f"2. Substitution du gabarit : usurpations réussies {classic_success}/{n} avec une base"
              f" classique, {chain_success}/{n} avec la blockchain.")

        # 3. Rejeu d'un coffre révoqué.
        det = 0
        for i in users[: max(1, n // 2)]:
            uid = f"u{i}"
            old = ledger.get_template(uid)
            old_blob = store.get(old.cid)
            ledger.revoke(uid, "test", sysm.endorsers)
            sysm.enroll(uid, load_xyt(db / f"{i}_3.xyt"))
            new = ledger.get_template(uid)
            store.overwrite(new.cid, old_blob)          # l'attaquant remet l'ancien coffre
            det += not sysm.verify(uid, load_xyt(db / f"{i}_2.xyt"))["accepted"]
        m = max(1, n // 2)
        print(f"3. Rejeu d'un coffre révoqué : {det}/{m} rejeux rejetés.")

        # 4. Modification d'une décision dans le journal d'audit.
        det = 0
        for blk in ledger.audit[:n]:
            saved = copy.deepcopy(blk["tx"])
            blk["tx"]["accepted"] = not blk["tx"]["accepted"]
            det += not ledger.verify_chain()
            blk["tx"] = saved
        print(f"4. Décision modifiée dans le journal : {det}/{min(n, len(ledger.audit))} modifications détectées.")

        # 5. Écriture par une seule organisation.
        refused = 0
        for i in users:
            try:
                ledger.register_template(f"x{i}", "0" * 64, "cid", "0" * 64, endorsers=("Org1",))
            except EndorsementError:
                refused += 1
        print(f"5. Écriture approuvée par une seule organisation : {refused}/{n} refusées.")
        print(f"Intégrité de la chaîne à la fin : {ledger.verify_chain()}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("db", type=Path)
    ap.add_argument("--n", type=int, default=50)
    a = ap.parse_args()
    main(a.db, a.n)
