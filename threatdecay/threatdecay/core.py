"""仇恨随时间指数衰减的目标锁定表。

语义
----
* 构造参数 ``window`` 与 ``halflife`` 必须是正的有限实数，``margin`` 必须
  是非负有限实数；任何不满足都在提交状态之前抛出 :class:`ValueError`。
* 每笔贡献 ``(amount_i, t_i)`` 对来源 ``source`` 在时刻 ``t`` 的当前仇恨为

      amount_i * 0.5 ** ((t - t_i) / halflife)

  当 ``t - t_i > window`` 时该贡献计为 0（严格超过窗口才过期；年龄恰好
  等于 window 仍计入）。:meth:`peak` 对任意 ``t`` 都返回与该解析式逐项
  一致的结果，查询不修改任何账本。
* 存储采用只追加的按来源日志（单一一事实来源）：

  - ``_times[source]``：每笔贡献的时刻 ``t_i``，同一来源按写入顺序非递减
    （``add`` 拒绝时间倒退）；
  - ``_prefix[source]``：归一化权重 ``w_i = amount_i * 2 ** (t_i / H)``
    的前缀和，``prefix[k]`` 为前 k 笔权重之和。

  读取时刻 ``t`` 时窗口边界为 ``t - window``，用二分找到首个
  ``t_i >= t - window`` 的位置 ``idx``，则窗口内归一化权重和为
  ``Q = prefix[-1] - prefix[idx]``，真实仇恨只需按时间差一次衰减：

      peak(source, t) = Q * 0.5 ** (t / halflife)
                      = Σ amount_i * 0.5 ** ((t - t_i) / halflife)

  二分与前缀和保证任意查询时刻（包括早于最近写入的时刻）结果都精确，
  且每笔贡献只保存一份。
* :meth:`target` 在所有来源中选最强者并执行绝对量滞回：现任目标只有在
  挑战者的衰减后值严格大于 ``现任值 + margin`` 时才切换；首次锁定不计
  切换，切换次数由 :meth:`switches` 返回。
* 性能：十万次 ``add`` 分散在两百来源、每次 ``add`` 后各查一次
  ``target`` 时，若每次 target 都对两百来源做二分扫描会超过预算。由于
  所有来源共用同一 halflife，同一时刻按 ``Q`` 排序与按衰减后真实值排序
  等价（公共正因子 ``0.5 ** (t / H)``），因此维护一个惰性失效的最大堆
  ``_heap``（元素 ``(-Q, 首次出现序号, source, version)``）：堆顶候选
  用上述二分路径精确复核，过期键弹出并压入修正键，摊还接近 O(log S)。
  若 ``target`` 收到早于已见时钟的倒退时刻，则退化为全量精确扫描，
  保证任何时刻语义正确。

仅使用 Python 标准库。
"""

import heapq
import math
from bisect import bisect_left

__all__ = ["ThreatDecay"]

#: ln 2，用于把 0.5 ** x 写成等价的 exp(-LN2 * x)，减少一次幂运算开销。
_LN2 = math.log(2.0)


def _as_float(value, name):
    """把 int/float 转成 float；超大整数等无法转换的情况统一为 ValueError。"""
    try:
        return float(value)
    except (OverflowError, ValueError, TypeError) as exc:
        raise ValueError("%s 必须是有限实数，收到 %r" % (name, value)) from exc


def _finite_real(value, name, *, positive=False, non_negative=False):
    """把输入校验为有限 ``float``；非法一律抛 :class:`ValueError`。

    ``bool`` 是 ``int`` 的子类，这里显式拒绝以保证参数语义确定；
    非 int/float、NaN、正负无穷以及越界符号同样拒绝。
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("%s 必须是有限实数，收到 %r" % (name, value))
    result = _as_float(value, name)
    if not math.isfinite(result):
        raise ValueError("%s 必须是有限数（不能是 NaN/Inf），收到 %r" % (name, value))
    if positive and result <= 0.0:
        raise ValueError("%s 必须为正数，收到 %r" % (name, value))
    if non_negative and result < 0.0:
        raise ValueError("%s 必须为非负数，收到 %r" % (name, value))
    return result


def _check_time(t):
    """校验时刻：必须是实数且不能为 NaN，返回 float。

    无穷时刻不在题面边界清单内，按浮点运算自然处理；NaN 与非数值拒绝。
    """
    # 精确类型元组同时拒绝 bool（bool 是 int 子类）与非数值，热路径开销最低。
    if type(t) not in (int, float):
        raise ValueError("t 必须是实数时刻，收到 %r" % (t))
    result = _as_float(t, "t")
    if math.isnan(result):
        raise ValueError("t 不能为 NaN")
    return result


def _check_source(source):
    if not isinstance(source, str) or source == "":
        raise ValueError("source 必须是非空字符串，收到 %r" % (source))


def _check_amount(amount):
    """校验 add 增量：正有限实数；bool/非数值/NaN/Inf/非正一律 ValueError。"""
    if type(amount) not in (int, float):
        raise ValueError("amount 必须是正有限数，收到 %r" % (amount))
    result = _as_float(amount, "amount")
    if not math.isfinite(result) or result <= 0.0:
        raise ValueError("amount 必须是正有限数，收到 %r" % (amount))
    return result


class ThreatDecay:
    """带窗口过期与绝对量滞回切换的仇恨衰减表（一次构造对应一个独立账本）。"""

    def __init__(self, window, halflife, margin):
        # 先完整校验三份配置；任一非法都不建立账本状态。
        self._window = _finite_real(window, "window", positive=True)
        self._halflife = _finite_real(halflife, "halflife", positive=True)
        self._margin = _finite_real(margin, "margin", non_negative=True)

        # 每源只追加日志：时刻列表与权重前缀和（权重由时刻与金额导出，
        # 无需另存一份权重列表）。
        self._times = {}
        self._prefix = {}
        # 每源最近一次 add 的时刻，用于拒绝同一来源的时间倒退。
        self._last_t = {}
        # 每源首次出现的序号，作为平局时的稳定次序（先出现者优先）。
        self._order = {}
        self._next_order = 0

        # 堆条目版本号与惰性最大堆：(-Q, order, source, version)。
        self._version = {}
        self._heap = []

        # 已见时刻的高水位（add/target）；target 早于它时走精确扫描兜底。
        self._clock = None

        self._locked = None  # 当前锁定目标；尚无目标时为 None
        self._switches = 0   # 已发生的切换次数（首次锁定不计）

    # ------------------------------------------------------------------ #
    # 数学与窗口查询
    # ------------------------------------------------------------------ #
    def _factor(self, t):
        """公共衰减因子 ``0.5 ** (t / halflife)``。"""
        return math.exp(-_LN2 * (t / self._halflife))

    def _qlive(self, source, t):
        """来源 ``source`` 在时刻 ``t`` 窗口内的归一化权重和 Q（精确）。

        非破坏性：只读取追加日志与前缀和，可在任意 ``t`` 重复调用。
        """
        times = self._times.get(source)
        if not times:
            return 0.0
        cutoff = t - self._window
        idx = bisect_left(times, cutoff)
        prefix = self._prefix[source]
        return prefix[-1] - prefix[idx]

    def _push_heap(self, source, q):
        version = self._version.get(source, 0) + 1
        self._version[source] = version
        heapq.heappush(
            self._heap,
            (-q, self._order[source], source, version),
        )

    # ------------------------------------------------------------------ #
    # 公共 API
    # ------------------------------------------------------------------ #
    def add(self, source, amount, t):
        """累加一笔仇恨，返回该源在时刻 ``t`` 衰减后的当前仇恨（float）。

        同一来源的 ``t`` 不得早于其上一次 ``add`` 的时刻（相等允许，
        表示同一时刻的多笔贡献）。空来源、非正/非有限增量、NaN 时刻、
        时间倒退均抛 :class:`ValueError`，且失败时不改变账本。
        """
        _check_source(source)
        amount = _check_amount(amount)
        t = _check_time(t)

        last_t = self._last_t.get(source)
        if last_t is not None and t < last_t:
            raise ValueError(
                "时间不能倒退：source=%r 上次更新时刻为 %r，本次为 %r"
                % (source, last_t, t)
            )
        self._last_t[source] = t
        if self._clock is None or t > self._clock:
            self._clock = t

        times = self._times.get(source)
        if times is None:
            times = []
            prefix = [0.0]
            self._times[source] = times
            self._prefix[source] = prefix
            self._order[source] = self._next_order
            self._next_order += 1
        else:
            prefix = self._prefix[source]

        # 归一化权重 w_i = amount * 2 ** (t_i / H)，并入前缀和。
        weight = amount * math.exp(_LN2 * (t / self._halflife))
        times.append(t)
        prefix.append(prefix[-1] + weight)

        # 入堆键取该源在本次写入时刻的精确窗口 Q（target 还会再复核）。
        q_win = self._qlive(source, t)
        self._push_heap(source, q_win)

        # 返回该源在 t 时刻的当前衰减后仇恨。
        return float(q_win * self._factor(t))

    def peak(self, source, t):
        """返回指定来源在时刻 ``t`` 的当前仇恨；未知来源返回 ``0.0``。"""
        _check_source(source)
        t = _check_time(t)
        q = self._qlive(source, t)
        return float(q * self._factor(t))

    def target(self, t):
        """返回时刻 ``t`` 的锁定目标来源名；没有任何来源时返回 ``None``。

        首次调用直接锁定当前最强者（不计切换）。之后按 margin 滞回：
        仅当最强挑战者的衰减后值严格超过 ``现任值 + margin`` 时切换，
        并累加 :meth:`switches`；否则维持现任。
        """
        t = _check_time(t)

        if self._clock is not None and t < self._clock:
            # 倒退时刻：堆的单调性前提不成立，退化为全量精确扫描。
            best, best_q = self._scan_best(t)
        else:
            self._clock = t
            best, best_q = self._heap_best(t)

        if best is None:
            return None
        return self._apply_lock(t, best, best_q)

    def switches(self):
        """返回自构造以来的目标切换次数（首次锁定不计）。"""
        return self._switches

    # ------------------------------------------------------------------ #
    # 目标选择与滞回
    # ------------------------------------------------------------------ #
    def _scan_best(self, t):
        """全量扫描所有来源，返回 ``(最强来源, 其窗口 Q)``。

        平局按首次出现序号（字典插入序）取先出现者，与堆的次序一致。
        """
        best = None
        best_q = -1.0
        for source in self._times:
            q = self._qlive(source, t)
            if q > best_q:
                best_q = q
                best = source
        return best, best_q if best is not None else 0.0

    def _heap_best(self, t):
        """惰性最大堆选最强来源，并用精确二分路径复核堆顶。

        堆条目可能因为 (a) 该源后续又有 add 而版本过期，或 (b) 入堆后
        查询时刻的窗口边界移动使 Q 变化；两类条目都会被弹出，后者压入
        修正键。每个堆条目至多弹出一次，摊还接近 O(log S)。
        """
        heap = self._heap
        while heap:
            neg_q, _order, source, version = heap[0]
            if version != self._version.get(source, 0):
                heapq.heappop(heap)
                continue

            q = self._qlive(source, t)
            if q == -neg_q:
                return source, q

            # 键相对当前窗口已过期：弹出旧条目并以精确 Q 压入修正条目。
            heapq.heappop(heap)
            self._push_heap(source, q)
        return None, 0.0

    def _apply_lock(self, t, best, best_q):
        factor = self._factor(t)
        best_value = best_q * factor

        locked = self._locked
        if locked is None:
            self._locked = best
            return best

        if best == locked:
            return locked

        locked_q = self._qlive(locked, t)
        locked_value = locked_q * factor
        if best_value > locked_value + self._margin:
            self._locked = best
            self._switches += 1
            return best
        return locked
