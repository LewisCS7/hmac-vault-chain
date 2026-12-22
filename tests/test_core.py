import os
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hvc import vault as vlt  # noqa: E402
from hvc.field import P, interpolate, poly_eval  # noqa: E402
from hvc.ledger import EndorsementError, LocalLedger  # noqa: E402
from hvc.minutiae import quantize  # noqa: E402
from hvc.storage import LocalCAS  # noqa: E402
from hvc.system import BiometricSystem, Config  # noqa: E402


def test_interpolation_retrouve_le_polynome():
    rng = random.Random(0)
    coeffs = [rng.randrange(P) for _ in range(9)]
    pts = [(x, poly_eval(coeffs, x)) for x in rng.sample(range(1, 10**9), 9)]
    assert interpolate(pts) == coeffs


def test_quantification_18_bits():
    q = quantize([(499, 499, 359.9)], 16)
    assert all(0 <= v < (1 << 18) for v in q)
    with pytest.raises(ValueError):
        quantize([(499, 0, 0)], 4)          # 499 / 4 = 124 > 63


def test_hmac_depend_de_la_cle():
    assert vlt.hmac_transform(b"a" * 32, 12345) != vlt.hmac_transform(b"b" * 32, 12345)


def test_coffre_seuil_exact():
    key = os.urandom(32)
    genuine = vlt.transform_set(key, range(1000, 1030))          # 30 points réels
    v, h = vlt.lock(genuine, degree=8, n_chaff=300)
    assert len(v.points) == 330
    g = sorted(genuine)
    assert vlt.unlock(v, g[:9], h)                               # k + 1 = 9 coïncidences
    assert not vlt.unlock(v, g[:8], h)                           # 8 ne suffisent pas
    assert not vlt.unlock(v, vlt.transform_set(key, range(5000, 5040)), h)


def test_bout_en_bout_et_alteration(tmp_path):
    rng = random.Random(1)
    base = [(rng.uniform(40, 460), rng.uniform(40, 460), rng.uniform(0, 360)) for _ in range(45)]
    other = [(rng.uniform(40, 460), rng.uniform(40, 460), rng.uniform(0, 360)) for _ in range(45)]
    store, ledger = LocalCAS(tmp_path), LocalLedger()
    s = BiometricSystem(os.urandom(32), os.urandom(32), store, ledger, Config(f=24, k=8))
    rec = s.enroll("alice", base)
    assert s.verify("alice", base)["accepted"]
    assert not s.verify("alice", other)["accepted"]
    blob = store.get(rec.cid)
    store.overwrite(rec.cid, blob[:-1] + bytes([blob[-1] ^ 1]))
    r = s.verify("alice", base)
    assert not r["accepted"] and "altéré" in r["reason"]
    assert ledger.verify_chain()
    assert all(s.verify_signature(b["tx"]) for b in ledger.audit)


def test_approbation_des_deux_organisations():
    ledger = LocalLedger()
    with pytest.raises(EndorsementError):
        ledger.register_template("u", "h", "c", "s", endorsers=("Org1",))


def test_revocation_puis_reenrolement(tmp_path):
    rng = random.Random(2)
    base = [(rng.uniform(40, 460), rng.uniform(40, 460), rng.uniform(0, 360)) for _ in range(45)]
    store, ledger = LocalCAS(tmp_path), LocalLedger()
    s = BiometricSystem(os.urandom(32), os.urandom(32), store, ledger, Config(f=24, k=8))
    s.enroll("bob", base)
    ledger.revoke("bob", "fuite", s.endorsers)
    assert not s.verify("bob", base)["accepted"]
    assert s.enroll("bob", base).version == 2
    assert s.verify("bob", base)["accepted"]
