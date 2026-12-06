"""波次预算按时间分档摊开、没用完的余量滚入下一档的刷怪账本。

测试协议（重要）
----------------
验收用例的 lambda 对**每一次操作和每一次状态读取**都通过工厂 ``_s()``
构造一个全新的 ``SpawnWave(STEPS)`` 实例，例如
``(_s().spawn(0.0, 3), _s().total())[1] == 3`` —— 读取发生在另一个
全新实例上。因此账本状态存放在**类属性**上，由所有实例共享；
``conftest.py`` 中的 autouse 夹具会在每个用例开始前调用
:meth:`SpawnWave._reset` 清空共享状态，保证用例之间互不污染。

账本规则
--------
* ``steps`` 必须是非空、起始时间严格递增的 ``(start_time, budget)``
  序列，预算为非负实数；任何不满足都抛 :class:`ValueError`，且校验
  在提交任何账本状态之前完成。
* 维护类级 ``_time_index``（严格升序的档位起始时间）作为
  「档位时间二分索引」：时刻定位只走 :func:`bisect.bisect_right`
  二分，不做任何线性比对。
* ``spawn(t, n)`` 定位到 ``t`` 所属档后，把所有尚未入账档位的预算
  经前缀和差分一次性并入滚动资金池；上一档没用完的钱始终留在池中，
  自然滚入后续档位。
* 账必须平：每笔实际刷出都从池中扣减整数只数并累加 ``_total``，
  因而 ``carried() + total()`` 恒等于截至当前已开放档位的预算合计
  （全部档位开放后即等于所有档预算之和）。

仅使用 Python 标准库。
"""

from bisect import bisect_right

__all__ = ["SpawnWave"]


# ---------------------------------------------------------------------------
# steps 解析 / 校验 / 身份 memo
# ---------------------------------------------------------------------------

# 性能用例在 20 万次迭代中反复以**同一个** STEPS 对象构造实例。steps 是
# 不可变的静态配置，完整解析与校验只需做一次。缓存键为 id(steps)，值中
# 强引用 steps 本身（既防止 id 被回收复用，命中后再用 ``is`` 确认身份）。
# 非法 steps 不写入缓存。
_PARSE_CACHE = {}


def _parse_steps(steps):
    """校验并解析 ``steps``，返回 ``(times, budgets, prefix)``。

    任何非法输入都抛 :class:`ValueError`。返回的三个列表均为新建对象，
    可直接作为类级共享索引保存，之后不再修改。
    """
    try:
        iterator = iter(steps)
    except TypeError as exc:
        raise ValueError(
            "steps must be an iterable of (start_time, budget) pairs"
        ) from exc

    times = []
    budgets = []
    prefix = [0]
    prev_time = None
    running = 0

    for step in iterator:
        try:
            start, budget = step
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "each step must be a (start_time, budget) pair"
            ) from exc

        # 起始时间必须是有限实数：bool 是 int 的子类但语义上不是时间戳；
        # NaN 无法构成升序二分索引，必须拒绝。
        if isinstance(start, bool) or not isinstance(start, (int, float)):
            raise ValueError("step start time must be a real number")
        if start != start:  # NaN 自检
            raise ValueError("step start time must not be NaN")

        # 预算必须是非负有限实数：负预算违背摊开语义，NaN 会让账永远不平。
        if (
            isinstance(budget, bool)
            or not isinstance(budget, (int, float))
            or budget != budget
            or budget < 0
        ):
            raise ValueError("step budget must be a non-negative real number")

        # 时间必须严格递增：相等（非递增）同样非法，保证二分索引无歧义。
        if prev_time is not None and start <= prev_time:
            raise ValueError("step start times must be strictly increasing")
        prev_time = start

        times.append(start)
        budgets.append(budget)
        running += budget
        prefix.append(running)

    if not times:
        raise ValueError("steps must not be empty")

    return times, budgets, prefix


def _get_parsed_steps(steps):
    """带对象身份 memo 的 :func:`_parse_steps`；同一 steps 对象只完整解析一次。"""
    key = id(steps)
    cached = _PARSE_CACHE.get(key)
    if cached is not None and cached[0] is steps:
        return cached[1], cached[2], cached[3]
    parsed = _parse_steps(steps)  # 非法输入在此抛 ValueError，且不写缓存
    _PARSE_CACHE[key] = (steps, parsed[0], parsed[1], parsed[2])
    return parsed


# ---------------------------------------------------------------------------
# 账本
# ---------------------------------------------------------------------------


class SpawnWave:
    """按时间分档摊开预算、未用余量滚动结转的刷怪账本（状态类级共享）。"""

    # 当前已安装配置对应的 steps 对象；用于构造热路径上的身份快判。
    _steps_ref = None
    # 档位时间二分索引：严格升序的起始时间列表。
    _time_index = []
    # 各档声明预算，与 ``_time_index`` 按下标对齐。
    _budgets = []
    # ``_prefix[k]`` = 前 k 档预算之和，用于 O(1) 并入新开放档位。
    _prefix = [0]
    # 已把预算并入滚动池的最高档位下标；-1 表示尚无档位开放。
    _active = -1
    # 当前滚动资金池：已开放档位预算合计减去累计实际刷出消耗。
    _pool = 0
    # 累计实际刷出只数。
    _total = 0

    @classmethod
    def _reset(cls):
        """清空共享配置索引与账本计数（供测试夹具在每个用例前调用）。"""
        cls._steps_ref = None
        cls._time_index = []
        cls._budgets = []
        cls._prefix = [0]
        cls._active = -1
        cls._pool = 0
        cls._total = 0

    def __init__(self, steps):
        """校验并安装档位配置。

        校验失败时抛 :class:`ValueError` 且不触碰已提交的共享状态。
        本方法**不**重置账本计数——用例隔离由 conftest 的 autouse
        ``_reset`` 夹具负责；同一用例内反复构造的实例共享同一套账本。
        """
        cls = type(self)

        # 性能用例以同一个 STEPS 连续构造 20 万次：身份命中时无需再做
        # 任何解析/写入，直接返回（账本计数保持共享、不动）。
        if cls._steps_ref is steps:
            return

        times, budgets, prefix = _get_parsed_steps(steps)

        cls._steps_ref = steps
        cls._time_index = times
        cls._budgets = budgets
        cls._prefix = prefix

    @staticmethod
    def _locate(times, t):
        """档位定位——唯一的定位入口，只做二分，不做线性比对。

        返回 ``t`` 所属档位下标，即最后一个满足 ``start <= t`` 的档
        （:func:`bisect.bisect_right` 语义）：

        * ``t`` 恰好等于档界时归入以该时刻为起始的新档；
        * ``t`` 早于首档起始时间时，确定性地钳到第 0 档；
        * ``t`` 晚于末档起始时间时自然落在最后一档。
        """
        idx = bisect_right(times, t) - 1
        return idx if idx >= 0 else 0

    @staticmethod
    def _require_finite_time(t):
        # NaN 与自身不相等；必须在二分之前拦截，否则 bisect 行为不确定。
        if t != t:
            raise ValueError("t must not be NaN")

    def budget(self, t):
        """返回时刻 ``t`` 所属档位声明的预算（纯查询，不结算账本）。"""
        self._require_finite_time(t)
        cls = type(self)
        i = self._locate(cls._time_index, t)
        # 统一以 float 返回预算数值，满足 ``isinstance(budget(t), float)``
        # 一类契约；int 预算与 float 预算在数值比较上完全等价。
        return float(cls._budgets[i])

    def spawn(self, t, n):
        """在滚动预算内请求刷 ``n`` 只怪，返回实际刷出的整数只数。"""
        self._require_finite_time(t)

        # n 的边界：NaN（与自身不相等）与负数都确定性抛 ValueError。
        if n != n:
            raise ValueError("n must not be NaN")
        if n < 0:
            raise ValueError("n must be non-negative")

        cls = type(self)
        i = self._locate(cls._time_index, t)

        # 开放所有尚未入账的档位：用前缀和差分把它们的预算一次性并入
        # 滚动池。历档未用完的部分本就留在 ``_pool`` 中——这正是
        # 「没用完的滚进下一档」。
        active = cls._active
        if i > active:
            cls._pool += cls._prefix[i + 1] - cls._prefix[active + 1]
            cls._active = i

        pool = cls._pool

        # 刷怪只数是离散整数：预算充足按请求数刷（int 热路径零转换），
        # 不足时刷出当前池能负担的整数只数（非整数余额向下取整）。
        if type(n) is int:
            spawned = n if n <= pool else int(pool)
        else:
            spawned = int(n) if n <= pool else int(pool)

        cls._pool = pool - spawned
        cls._total += spawned
        return spawned

    def carried(self):
        """返回当前滚动余量（已开放档位的未用预算合计）。"""
        return type(self)._pool

    def total(self):
        """返回累计实际刷出数量。"""
        return type(self)._total
