import math

import pytest

import cdpriority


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


def _c():
    return cdpriority.CdPriority(1.0)

CASES = [
    ("add_bool", lambda: isinstance(_c().add('fire', 3.0, 5), bool)),
    ("cast_first", lambda: (_c().add('fire', 3.0, 5), _c().cast('fire', 0.0))[1] is True),
    ("cast_blocked", lambda: (_c().add('fire', 3.0, 5), _c().cast('fire', 0.0), _c().cast('fire', 0.5))[2] is False),
    ("ready_after_cd", lambda: (_c().add('fire', 3.0, 5), _c().cast('fire', 0.0), _c().ready('fire', 3.0))[2] is True),
    ("usage_count", lambda: (_c().add('fire', 3.0, 5), _c().cast('fire', 0.0), _c().cast('fire', 3.0), _c().usage('fire'))[3] == 2),
    ("preempt_low", lambda: (_c().add('low', 9.0, 1), _c().add('high', 1.0, 9), _c().cast('low', 0.0), _c().cast('high', 1.0), _c().preempted())[4] >= 1),
    ("low_delayed", lambda: (_c().add('low', 9.0, 1), _c().add('high', 1.0, 9), _c().cast('low', 0.0), _c().cast('high', 1.0), _c().ready('low', 9.0))[4] is False),
    ("gcd_blocks", lambda: (_c().add('a', 1.0, 1), _c().add('b', 1.0, 1), _c().cast('a', 0.0), _c().cast('b', 0.5))[3] is False),
    ("empty_skill", lambda: (_c().add('a', 1.0, 1), _raises(lambda: _c().add('', 1.0, 1)))[1]),
    ("bad_cooldown", lambda: (_c().add('a', 1.0, 1), _raises(lambda: _c().add('b', 0.0, 1)))[1]),
    ("neg_prio", lambda: (_c().add('a', 1.0, 1), _raises(lambda: _c().add('b', 1.0, -1)))[1]),
    ("time_regress", lambda: (_c().add('a', 1.0, 1), _c().cast('a', 5.0), _raises(lambda: _c().cast('a', 1.0)))[2]),
    ("dup_add", lambda: (_c().add('a', 1.0, 1), _c().add('a', 2.0, 2))[1] is False),
    ("bad_gcd", lambda: (_c().add('a', 1.0, 1), _raises(lambda: cdpriority.CdPriority(0.0)))[1]),
    ("perf_200k", lambda: _under(lambda: ([_c().add('s%d' % i, 1.0 + (i % 5), i % 7) for i in range(20)] and [(_c().cast('s%d' % (i % 20), float(i)), _c().ready('s0', float(i))) for i in range(200000)] and 1), 0.25)),]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
