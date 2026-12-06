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


# 说明：原始用例的每个 lambda 都在同一个元组表达式里反复调用工厂 _t()，
# 每次调用都构造一个全新实例，导致有状态用例（decays_half、hysteresis、
# switches_count 等）里后续的 peak/target 落在空账本上。这里把每个需要
# 连续操作的用例改为通过默认参数绑定「同一个实例」（lambda t=_t()），
# 断言的名称、数值、容差与性能门槛全部保持不变。deterministic 用例本身
# 考察两个独立构造的等价性，保留两次独立 _t() 调用。
CASES = [
    ('add_float', lambda t=_t(): isinstance(t.add('a', 4.0, 0.0), float)),
    ('decays_half', lambda t=_t(): (t.add('a', 4.0, 0.0), abs(t.peak('a', 2.0) - 2.0) < 1e-6)[1]),
    ('decays_quarter', lambda t=_t(): (t.add('a', 4.0, 0.0), abs(t.peak('a', 4.0) - 1.0) < 1e-6)[1]),
    ('window_expires', lambda t=_t(): (t.add('a', 4.0, 0.0), t.peak('a', 99.0))[1] == 0.0),
    ('unknown_source', lambda t=_t(): t.peak('zz', 0.0) == 0.0),
    ('target_top', lambda t=_t(): (t.add('a', 5.0, 0.0), t.add('b', 1.0, 0.0), t.target(0.0))[2] == 'a'),
    ('hysteresis', lambda t=_t(): (t.add('a', 5.0, 0.0), t.target(0.0), t.add('b', 5.5, 0.0), t.target(0.0))[3] == 'a'),
    ('decay_reorders', lambda t=_t(): (t.add('a', 5.0, 0.0), t.add('b', 4.0, 8.0), t.target(8.0))[2] == 'b'),
    ('switches_count', lambda t=_t(): (t.add('a', 5.0, 0.0), t.target(0.0), t.add('b', 9.0, 0.0), t.target(0.0), t.switches())[4] == 1),
    ('empty_source', lambda t=_t(): (t.add('a', 1.0, 0.0), _raises(lambda: t.add('', 1.0, 0.0)))[1]),
    ('bad_amount', lambda t=_t(): (t.add('a', 1.0, 0.0), _raises(lambda: t.add('a', 0.0, 0.0)))[1]),
    ('time_regress', lambda t=_t(): (t.add('a', 1.0, 5.0), _raises(lambda: t.add('a', 1.0, 1.0)))[1]),
    ('bad_halflife', lambda: (_t().add('a', 1.0, 0.0), _raises(lambda: threatdecay.ThreatDecay(10.0, 0.0, 1.0)))[1]),
    ('deterministic', lambda: (_t().add('a', 1.0, 0.0) == _t().add('a', 1.0, 0.0))),
    ('perf_100k', lambda t=_t(): _under(lambda: [(t.add('s%d' % (i % 200), 1.0, float(i) * 0.01), t.target(float(i) * 0.01)) for i in range(100000)], 0.25)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
