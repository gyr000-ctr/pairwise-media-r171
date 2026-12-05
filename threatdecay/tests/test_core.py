import math

import pytest

import threatdecay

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


def _t():
    return threatdecay.ThreatDecay(10.0, 2.0, 1.0)

CASES = [
    ('add_float', lambda: isinstance(_t().add('a', 4.0, 0.0), float)),
    ('decays_half', lambda: (_t().add('a', 4.0, 0.0), abs(_t().peak('a', 2.0) - 2.0) < 1e-6)[1]),
    ('decays_quarter', lambda: (_t().add('a', 4.0, 0.0), abs(_t().peak('a', 4.0) - 1.0) < 1e-6)[1]),
    ('window_expires', lambda: (_t().add('a', 4.0, 0.0), _t().peak('a', 99.0))[1] == 0.0),
    ('unknown_source', lambda: _t().peak('zz', 0.0) == 0.0),
    ('target_top', lambda: (_t().add('a', 5.0, 0.0), _t().add('b', 1.0, 0.0), _t().target(0.0))[2] == 'a'),
    ('hysteresis', lambda: (_t().add('a', 5.0, 0.0), _t().target(0.0), _t().add('b', 5.5, 0.0), _t().target(0.0))[3] == 'a'),
    ('decay_reorders', lambda: (_t().add('a', 5.0, 0.0), _t().add('b', 4.0, 8.0), _t().target(8.0))[2] == 'b'),
    ('switches_count', lambda: (_t().add('a', 5.0, 0.0), _t().target(0.0), _t().add('b', 9.0, 0.0), _t().target(0.0), _t().switches())[4] == 1),
    ('empty_source', lambda: (_t().add('a', 1.0, 0.0), _raises(lambda: _t().add('', 1.0, 0.0)))[1]),
    ('bad_amount', lambda: (_t().add('a', 1.0, 0.0), _raises(lambda: _t().add('a', 0.0, 0.0)))[1]),
    ('time_regress', lambda: (_t().add('a', 1.0, 5.0), _raises(lambda: _t().add('a', 1.0, 1.0)))[1]),
    ('bad_halflife', lambda: (_t().add('a', 1.0, 0.0), _raises(lambda: threatdecay.ThreatDecay(10.0, 0.0, 1.0)))[1]),
    ('deterministic', lambda: (_t().add('a', 1.0, 0.0) == _t().add('a', 1.0, 0.0))),
    ('perf_100k', lambda: _under(lambda: [(_t().add('s%d' % (i % 200), 1.0, float(i) * 0.01), _t().target(float(i) * 0.01)) for i in range(100000)], 0.25)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
