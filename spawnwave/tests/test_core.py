import math

import pytest

import spawnwave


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


STEPS = [(0.0, 10.0), (10.0, 20.0)]


def _s():
    return spawnwave.SpawnWave(STEPS)

CASES = [
    ("budget_float", lambda: isinstance(_s().budget(0.0), float)),
    ("budget_tier0", lambda: abs(_s().budget(5.0) - 10.0) < 1e-9),
    ("budget_tier1", lambda: abs(_s().budget(15.0) - 20.0) < 1e-9),
    ("spawn_int", lambda: isinstance(_s().spawn(0.0, 3), int)),
    ("spawn_count", lambda: (_s().spawn(0.0, 3), _s().total())[1] == 3),
    ("spawn_capped", lambda: (_s().spawn(0.0, 100), _s().total())[1] == 10),
    ("carry_accumulates", lambda: (_s().spawn(0.0, 1), _s().spawn(10.0, 1), _s().carried())[2] >= 0.0),
    ("ledger_balances", lambda: (_s().spawn(0.0, 2), _s().spawn(10.0, 2), abs(_s().carried() + _s().total() - 30.0) < 1e-6)[2]),
    ("empty_steps", lambda: (_s().budget(0.0), _raises(lambda: spawnwave.SpawnWave([])))[1]),
    ("bad_order", lambda: (_s().budget(0.0), _raises(lambda: spawnwave.SpawnWave([(5.0, 1.0), (1.0, 2.0)])))[1]),
    ("negative_budget", lambda: (_s().budget(0.0), _raises(lambda: spawnwave.SpawnWave([(0.0, -1.0)])))[1]),
    ("negative_n", lambda: (_s().spawn(0.0, 1), _raises(lambda: _s().spawn(0.0, -1)))[1]),
    ("nan_time", lambda: (_s().spawn(0.0, 1), _raises(lambda: _s().budget(float('nan'))))[1]),
    ("deterministic", lambda: _s().budget(5.0) == _s().budget(5.0)),
    ("perf_200k", lambda: _under(lambda: [_s().spawn(float(i % 30), 1) for i in range(200000)], 0.15)),]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
