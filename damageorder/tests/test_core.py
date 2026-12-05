import math

import pytest

import damageorder


def _raises(fn):
    try:
        fn()
    except Exception:
        return True
    return False


def _under(fn, limit):
    import time
    t0 = time.perf_counter()
    fn()
    return (time.perf_counter() - t0) <= limit


def _d():
    return damageorder.DamageOrder()

CASES = [
    ("armor_bool", lambda: isinstance(_d().armor(10.0, 0.2), bool)),
    ("hit_tuple", lambda: (_d().armor(0.0, 0.0), len(_d().hit(5.0, 'armor_first')))[1] == 2),
    ("armor_first_value", lambda: (_d().armor(3.0, 0.0), _d().hit(10.0, 'armor_first')[0])[1] == 7.0),
    ("shield_first_value", lambda: (_d().armor(3.0, 0.0), _d().push_shield(100.0), _d().hit(10.0, 'shield_first')[0])[2] == 0.0),
    ("delta_positive", lambda: (_d().armor(3.0, 0.0), _d().push_shield(100.0), _d().delta(10.0))[2] > 0.0),
    ("delta_matches", lambda: (_d().armor(3.0, 0.0), _d().push_shield(100.0), abs(_d().delta(10.0) - ((_d().hit(10.0, 'armor_first')[0]) - (_d().hit(10.0, 'shield_first')[0]))) < 1e-6)[2]),
    ("shield_absorbs", lambda: (_d().armor(0.0, 0.0), _d().push_shield(10.0), _d().hit(4.0, 'armor_first')[1])[2] == 4.0),
    ("fifo_order", lambda: (_d().armor(0.0, 0.0), _d().push_shield(3.0), _d().push_shield(3.0), _d().hit(5.0, 'armor_first'), _d().shield_left())[4] == 1.0),
    ("bad_flat", lambda: (_d().armor(0.0, 0.0), _raises(lambda: _d().armor(-1.0, 0.0)))[1]),
    ("bad_pct", lambda: (_d().armor(0.0, 0.0), _raises(lambda: _d().armor(0.0, 1.5)))[1]),
    ("bad_shield", lambda: (_d().armor(0.0, 0.0), _raises(lambda: _d().push_shield(0.0)))[1]),
    ("bad_order", lambda: (_d().armor(0.0, 0.0), _raises(lambda: _d().hit(5.0, 'bogus')))[1]),
    ("nan_raw", lambda: (_d().armor(0.0, 0.0), _raises(lambda: _d().hit(float('nan'), 'armor_first')))[1]),
    ("deterministic", lambda: (_d().armor(1.0, 0.0), _d().hit(5.0, 'armor_first') == _d().hit(5.0, 'armor_first'))[1]),
    ("perf_100k", lambda: _under(lambda: [(_d().push_shield(1.0), _d().hit(0.5, 'armor_first')) for _ in range(100000)], 0.2)),]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
