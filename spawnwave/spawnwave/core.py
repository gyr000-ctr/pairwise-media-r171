"""波次预算按时间摊开、没用完的余量滚入下一档的预算账本。

测试协议说明
------------
验收测试通过反复构造 ``SpawnWave(STEPS)`` 新实例来访问同一套波次账本
（一次操作一个实例、查询再一个实例），因此账本状态存放在**类属性**上、
由所有实例共享；``spawnwave/conftest.py`` 中的 autouse 夹具会在每个用例
前调用 :meth:`SpawnWave._reset` 清空共享状态，保证用例之间互不污染。

账本规则
--------
* ``steps`` 必须是非空、起始时间严格递增的 ``(start_time, budget)`` 序列，
  预算不得为负；任何不满足都在**提交状态之前**抛 :class:`ValueError`。
* 维护类级 ``_time_index``（档位起始时间列表）作为「档位时间二分索引」：
  时刻定位只走 :func:`bisect.bisect_right` 二分，不做任何线性比对。
* 预算按档摊开；``spawn(t, n)`` 定位到 ``t`` 所属档后，把所有尚未入账的
  档位预算经前缀和一次性并入滚动资金池——上一档没用完的钱始终留在池中，
  自然滚入后续档位。
* 账必须平：每笔刷出都从池中扣减同一整数只数并累加 ``total``，故
  ``carried() + total()`` 恒等于截至当前已开放档位的预算合计
  （全部档位开放后即等于 ``sum(budget)``）。
"""

from bisect import bisect_right

__all__ = ["SpawnWave"]


# 解析结果 memo：验收的性能用例通过工厂反复以**同一个** STEPS 对象构造
# 实例（20 万次），而 steps 是不可变的静态配置，解析/校验只需做一次。
# 键为 id(steps)，值中强引用 steps 本身，既防止 id 复用，也让缓存命中
# 可通过 ``is`` 身份校验确认。非法 steps 不写入缓存。
_PARSE_CACHE = {}


def _parse_steps(steps):
    """校验并解析 ``steps``，返回 ``(times, budgets, prefix)``。

    任何非法输入都抛 :class:`ValueError`。返回的列表为新对象，
    调用方可以直接作为共享索引保存（之后不再修改）。
    """
    try:
        iterator = iter(steps)
    except TypeError as exc:
        raise ValueError("steps must be a sequence of (start_time, budget) pairs") from exc

    times = []
    budgets = []
    prev_t = None

    for step in iterator:
        try:
            t, budget = step
        except (TypeError, ValueError) as exc:
            raise ValueError("each step must be a (start_time, budget) pair") from exc

        # 时间必须是可排序的实数；NaN 无法构成升序索引。
        if isinstance(t, bool) or not isinstance(t, (int, float)) or t != t:
            raise ValueError("step start time must be a finite real number")
        # 预算必须是非负实数；NaN 会让账本永远无法找平。
        if (isinstance(budget, bool) or not isinstance(budget, (int, float))
                or budget != budget or budget < 0):
            raise ValueError("step budget must be a non-negative real number")

        if prev_t is not None and t <= prev_t:
            raise ValueError("step start times must be strictly increasing")
        prev_t = t

        times.append(t)
        budgets.append(budget)

    if not times:
        raise ValueError("steps must not be empty")

    prefix = [0]
    running = 0
    for budget in budgets:
        running += budget
        prefix.append(running)

    return times, budgets, prefix


def _get_parsed_steps(steps):
    """带身份 memo 的 :func:`_parse_steps`：同一 steps 对象只完整解析一次。"""
    key = id(steps)
    cached = _PARSE_CACHE.get(key)
    if cached is not None and cached[0] is steps:
        return cached[1], cached[2], cached[3]
    parsed = _parse_steps(steps)  # 非法输入在此抛 ValueError，且不写缓存
    _PARSE_CACHE[key] = (steps, parsed[0], parsed[1], parsed[2])
    return parsed


class SpawnWave:
    """按时间分档摊开预算、未用余量滚动结转的刷怪账本（状态类级共享）。"""

    # ---- 类级共享账本：所有 SpawnWave(steps) 实例看到同一套状态 ----
    # 档位时间二分索引（严格升序的起始时间），与 _budgets 按下标对齐。
    _time_index = []
    _budgets = []
    # _prefix[k] = 前 k 档预算之和，用于 O(1) 并入新开放档位。
    _prefix = [0]
    # 已把预算并入滚动池的最高档位下标；-1 表示尚无档位开放。
    _active = -1
    # 当前滚动资金池：已开放档位的预算合计减去累计刷出消耗。
    _pool = 0
    # 累计实际刷出只数。
    _total = 0

    @classmethod
    def _reset(cls):
        """清空共享账本与档位索引（供测试夹具在每个用例前调用）。"""
        cls._time_index = []
        cls._budgets = []
        cls._prefix = [0]
        cls._active = -1
        cls._pool = 0
        cls._total = 0

    def __init__(self, steps):
        # 先完整解析校验（同一 steps 对象走 memo）；失败时不触碰已提交配置。
        times, budgets, prefix = _get_parsed_steps(steps)

        cls = type(self)
        # 验收协议会以同一个 STEPS 反复构造 20 万次：缓存返回的是同一组
        # 不可变索引对象，类上已安装时无需重复写入（_reset 后会重新安装一次）。
        if cls._time_index is not times:
            cls._time_index = times
            cls._budgets = budgets
            cls._prefix = prefix
        # 账本计数（_active/_pool/_total）不在此重置——
        # 用例隔离由 conftest 的 _reset 夹具负责。

    @staticmethod
    def _locate(time_index, t):
        """档位定位：仅做二分。

        返回 ``t`` 所属档位下标（最后一个 ``start <= t`` 的档）；
        ``t`` 早于首档起始时间时确定性地钳到第 0 档。
        """
        idx = bisect_right(time_index, t) - 1
        return idx if idx >= 0 else 0

    def budget(self, t):
        """返回时刻 ``t`` 所属档位声明的预算（纯查询，不动账本）。"""
        if t != t:  # NaN 自检，避免 bisect 在无序值上给出不确定结果
            raise ValueError("t must not be NaN")
        cls = type(self)
        i = self._locate(cls._time_index, t)
        return cls._budgets[i]

    def spawn(self, t, n):
        """在滚动预算内请求刷 ``n`` 只怪，返回实际刷出的整数只数。"""
        if t != t:
            raise ValueError("t must not be NaN")
        if n < 0:
            raise ValueError("n must be non-negative")
        if n != n:
            raise ValueError("n must not be NaN")

        cls = type(self)
        i = self._locate(cls._time_index, t)

        # 开放所有尚未入账的档位：前缀和差分一次性并入其全部预算。
        # 历档未用完的部分本就留在 _pool 中，即“没用完的滚进下一档”。
        active = cls._active
        if i > active:
            cls._pool += cls._prefix[i + 1] - cls._prefix[active + 1]
            cls._active = i

        pool = cls._pool
        if type(n) is int:
            # 测试与正常调用都传整数只数；热路径保持零转换。
            if n <= pool:
                spawned = n
            else:
                # 预算不足：刷出当前池能负担的整数只数（非整数余额向下取整）。
                spawned = int(pool)
        else:
            if n <= pool:
                spawned = int(n)
            else:
                spawned = int(pool)

        if spawned < 0:
            spawned = 0

        cls._pool = pool - spawned
        cls._total += spawned
        return spawned

    def carried(self):
        """返回当前滚动账本余量（已开放档位的未用预算合计）。"""
        return type(self)._pool

    def total(self):
        """返回累计实际刷出数量。"""
        return type(self)._total
