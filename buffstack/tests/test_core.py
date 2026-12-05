import math

import pytest

import buffstack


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


def _b():
    return buffstack.BuffStack(3)

CASES = [
    ("apply_int", lambda: isinstance(_b().apply('burn', 'dot', 1, 3.0), int)),
    ("stack_grows", lambda: (_b().apply('burn', 'dot', 1, 3.0), _b().apply('burn', 'dot', 1, 3.0), _b().stacks('burn'))[2] == 2),
    ("stack_cap", lambda: ([_b().apply('burn', 'dot', 1, 3.0) for _ in range(8)], _b().stacks('burn'))[1] == 3),
    ("group_exclusive", lambda: (_b().apply('weak', 'cc', 1, 3.0), _b().apply('stun', 'cc', 5, 3.0), _b().active())[2] == ['stun']),
    ("active_sorted", lambda: (_b().apply('a', 'g1', 1, 3.0), _b().apply('b', 'g2', 9, 3.0), _b().active()[0])[2] == 'b'),
    ("expire", lambda: (_b().apply('burn', 'dot', 1, 1.0), _b().tick(2.0), _b().active())[2] == []),
    ("unknown_stacks", lambda: _b().stacks('zz') == 0),
    ("empty_name", lambda: (_b().apply('a', 'g', 1, 1.0), _raises(lambda: _b().apply('', 'g', 1, 1.0)))[1]),
    ("bad_duration", lambda: (_b().apply('a', 'g', 1, 1.0), _raises(lambda: _b().apply('b', 'g', 1, 0.0)))[1]),
    ("nan_power", lambda: (_b().apply('a', 'g', 1, 1.0), _raises(lambda: _b().apply('b', 'g', float('nan'), 1.0)))[1]),
    ("negative_dt", lambda: (_b().apply('a', 'g', 1, 1.0), _raises(lambda: _b().tick(-1.0)))[1]),
    ("bad_max", lambda: (_b().apply('a', 'g', 1, 1.0), _raises(lambda: buffstack.BuffStack(0)))[1]),
    ("tick_ttl", lambda: (_b().apply('a', 'g', 1, 5.0), _b().tick(1.0), _b().stacks('a'))[2] == 1),
    ("deterministic", lambda: (_b().apply('a', 'g', 1, 1.0) == _b().apply('a', 'g', 1, 1.0))),
    ("perf_100k", lambda: _under(lambda: [(_b().apply('s%d' % (i % 50), 'g%d' % (i % 9), i % 4, 2.0), _b().tick(0.001)) for i in range(100000)], 0.25)),]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
