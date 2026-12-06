"""仇恨随时间指数衰减的目标锁定表。

语义
----
* 构造参数 ``window`` 与 ``halflife`` 必须是正的有限实数，``margin`` 必须
  是非负有限实数；任何不满足都在建立账本状态之前抛出 :class:`ValueError`。
* 每笔贡献 ``(amount_i, t_i)`` 对来源 ``source`` 在时刻 ``t`` 的当前仇恨为

      amount_i * 0.5 ** ((t - t_i) / halflife)

  当 ``t - t_i > window`` 时该贡献计为 0（严格超过窗口才过期；年龄恰好
  等于 window 仍计入）。:meth:`peak` 对任意 ``t``（包括早于最近写入的
  时刻）都返回与该解析式逐项一致的结果，且查询不修改任何账本。
* 存储采用只追加的按来源日志（单一事实来源），即题面要求的两张结构：

  - ``_times[source]``：每笔贡献的时刻 ``t_i``，同一来源按写入顺序非递减
    （``add`` 拒绝该来源的时间倒退）；
  - ``_prefix[source]``：归一化权重 ``w_i = amount_i * 2 ** (t_i / H)``
    的前缀和，``prefix[k]`` 为前 k 笔权重之和。
    另有 ``_last_t[source]`` 记录每源上次更新时刻，供倒退校验。

  读取时刻 ``t`` 时窗口边界为 ``t - window``，用二分找到首个
  ``t_i >= t - window`` 的位置 ``idx``，则窗口内归一化权重和为
  ``Q = prefix[-1] - prefix[idx]``，真实仇恨只需按时间差一次衰减：

      peak(source, t) = Q * 0.5 ** (t / halflife)
                      = Σ amount_i * 0.5 ** ((t - t_i) / halflife)

  二分与前缀和保证任意查询时刻结果都精确，且每笔贡献只保存一份。
* :meth:`target` 在所有来源中选最强者并执行绝对量滞回：现任目标只有在
  挑战者的衰减后值严格大于 ``现任值 + margin`` 时才切换；首次锁定不计
  切换，切换次数由 :meth:`switches` 返回。
* 性能：所有来源共用同一 halflife，同一时刻按 ``Q`` 排序与按衰减后真实
  值排序等价（公共正因子 ``0.5 ** (t / H)``），故维护惰性失效最大堆
  ``_heap``（元素 ``(-Q, 首次出现序号, source, version)``）。每次 ``add``
  都会令该源旧条目过期，若只追加不清理堆会膨胀到与总 add 次数同阶；因此
  当堆长度超过来源数的常数倍时，用各源当前版本的精确 Q 整体重建堆，把堆
  规模稳定在 O(来源数)，堆操作保持 O(log S)。堆顶候选始终走二分精确复核，
  过期键弹出并压入修正键。若 ``target`` 收到早于已见时钟的倒退时刻，则
  退化为全量精确扫描，保证任何时刻语义正确。

仅使用 Python 标准库。
"""

import heapq
import math
from bisect import bisect_left

__all__ = ["ThreatDecay"]

#: ln 2，用于把 0.5 ** x 写成等价的 exp(-LN2 * x)，少一次幂运算。
_LN2 = math.log(2.0)


def _to_float(value, name):
    """转成 float；已经是 float 时直接返回，无法转换的输入统一报 ValueError。"""
    if type(value) is float:
        return value
    try:
        return float(value)
    except (OverflowError, ValueError, TypeError) as exc:
        raise ValueError("%s 必须是有限实数，收到 %r" % (name, value)) from exc


def _finite(value, name, *, positive=False, non_negative=False):
    """把构造参数校验为有限 float；bool/非数值/NaN/Inf/越界符号一律拒绝。"""
    # bool 是 int 的子类，这里显式拒绝以保证参数语义确定。
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("%s 必须是有限实数，收到 %r" % (name, value))
    result = _to_float(value, name)
    if not math.isfinite(result):
        raise ValueError("%s 必须是有限数（不能是 NaN/Inf），收到 %r" % (name, value))
    if positive and result <= 0.0:
        raise ValueError("%s 必须为正数，收到 %r" % (name, value))
    if non_negative and result < 0.0:
        raise ValueError("%s 必须为非负数，收到 %r" % (name, value))
    return result


def _parse_amount(value):
    """add 增量：正有限实数；bool/非数值/NaN/Inf/非正一律 ValueError。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("amount 必须是正有限数，收到 %r" % (value))
    result = _to_float(value, "amount")
    if not math.isfinite(result) or result <= 0.0:
        raise ValueError("amount 必须是正有限数，收到 %r" % (value))
    return result


def _parse_time(value):
    """时刻 t：int/float 且非 NaN；bool 与非数值拒绝。返回 float。

    无穷时刻不在题面边界清单内，按浮点运算自然处理；NaN 明确拒绝。
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("t 必须是实数时刻，收到 %r" % (value))
    result = _to_float(value, "t")
    if math.isnan(result):
        raise ValueError("t 不能为 NaN")
    return result


class ThreatDecay:
    """带窗口过期与绝对量滞回切换的仇恨衰减表（一次构造对应一个独立账本）。"""

    # 固定属性集合：省掉每个实例的 __dict__，热路径属性访问更快、占用更小。
    __slots__ = (
        "_window", "_halflife", "_margin",
        "_times", "_prefix", "_last_t", "_order", "_next_order",
        "_version", "_heap", "_clock", "_factor_t", "_factor_v",
        "_locked", "_switches",
    )

    def __init__(self, window, halflife, margin):
        # 先完整校验三份配置；任一非法都不建立账本状态。
        self._window = _finite(window, "window", positive=True)
        self._halflife = _finite(halflife, "halflife", positive=True)
        self._margin = _finite(margin, "margin", non_negative=True)

        # 每源只追加日志：时刻列表与权重前缀和（权重由时刻与金额导出）。
        self._times = {}
        self._prefix = {}
        # 每源最近一次 add 的时刻（题面要求的「上次更新时刻」结构）。
        self._last_t = {}
        # 每源首次出现序号，作为平局时的稳定次序（先出现者优先）。
        self._order = {}
        self._next_order = 0

        # 堆条目版本号与惰性最大堆：(-Q, order, source, version)。
        self._version = {}
        self._heap = []

        # 已见时刻高水位（add/target）；target 早于它时走精确扫描兜底。
        self._clock = None
        # 公共衰减因子缓存：连续的 add/target 同一时刻时复用，省一次 exp。
        self._factor_t = None
        self._factor_v = 0.0

        self._locked = None  # 当前锁定目标；尚无目标时为 None
        self._switches = 0   # 已发生的切换次数（首次锁定不计）

    # ------------------------------------------------------------------ #
    # 公共 API
    # ------------------------------------------------------------------ #
    def add(self, source, amount, t):
        """累加一笔仇恨，返回该源在时刻 ``t`` 衰减后的当前仇恨（float）。

        同一来源的 ``t`` 不得早于其上一次 ``add`` 的时刻（相等允许，表示
        同一时刻的多笔贡献）。空来源、非正/非有限增量、NaN 时刻、时间倒退
        均抛 :class:`ValueError`，且失败时不改变账本。
        """
        if not isinstance(source, str) or source == "":
            raise ValueError("source 必须是非空字符串，收到 %r" % (source,))
        amount = _parse_amount(amount)
        t = _parse_time(t)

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

        # 公共衰减因子 factor(t)=0.5**(t/H)；同一时刻紧接的 target 可复用。
        factor = self._factor(t)
        # 归一化权重 w_i = amount * 2 ** (t_i / H) = amount / factor(t_i)。
        times.append(t)
        prefix.append(prefix[-1] + amount / factor)

        # 该源在写入时刻窗口内的精确 Q（内联二分，省一次方法调用）。
        idx = bisect_left(times, t - self._window)
        q = prefix[-1] - prefix[idx]

        version = self._version.get(source, 0) + 1
        self._version[source] = version
        heapq.heappush(self._heap, (-q, self._order[source], source, version))

        # 堆只增不清会膨胀到与总 add 次数同阶；按来源数定期整体重建，
        # 仅保留各源当前版本，把堆规模稳定在 O(来源数)。
        if len(self._heap) > 4 * len(self._times) + 64:
            self._rebuild(t)

        return q * factor

    def peak(self, source, t):
        """返回指定来源在时刻 ``t`` 的当前仇恨；未知来源返回 ``0.0``。"""
        if not isinstance(source, str) or source == "":
            raise ValueError("source 必须是非空字符串，收到 %r" % (source,))
        t = _parse_time(t)
        times = self._times.get(source)
        if not times:
            return 0.0
        prefix = self._prefix[source]
        idx = bisect_left(times, t - self._window)
        return (prefix[-1] - prefix[idx]) * self._factor(t)

    def target(self, t):
        """返回时刻 ``t`` 的锁定目标来源名；没有任何来源时返回 ``None``。

        首次调用直接锁定当前最强者（不计切换）。之后按 margin 滞回：仅当
        最强挑战者的衰减后值严格超过 ``现任值 + margin`` 时切换并累加
        :meth:`switches`，否则维持现任。
        """
        t = _parse_time(t)
        if not self._times:
            return None

        if self._clock is not None and t < self._clock:
            # 倒退时刻：堆的单调性前提不成立，退化为全量精确扫描。
            best, best_q = self._scan_best(t)
        else:
            self._clock = t
            best, best_q = self._heap_best(t)

        if best is None:
            return None

        locked = self._locked
        if locked is None:
            self._locked = best
            return best
        if best == locked:
            return locked

        # 公共正因子可约，滞回比较在 Q 空间与真实值空间等价。
        locked_times = self._times[locked]
        locked_prefix = self._prefix[locked]
        li = bisect_left(locked_times, t - self._window)
        locked_q = locked_prefix[-1] - locked_prefix[li]
        if best_q > locked_q + self._margin / self._factor(t):
            self._locked = best
            self._switches += 1
            return best
        return locked

    def switches(self):
        """返回自构造以来的目标切换次数（首次锁定不计）。"""
        return self._switches

    # ------------------------------------------------------------------ #
    # 内部工具
    # ------------------------------------------------------------------ #
    def _factor(self, t):
        """公共衰减因子 ``0.5 ** (t / halflife)``，带时刻缓存。"""
        if t == self._factor_t:
            return self._factor_v
        factor = math.exp(-_LN2 * (t / self._halflife))
        self._factor_t = t
        self._factor_v = factor
        return factor

    def _rebuild(self, t):
        """用各源当前版本的精确窗口 Q 重建最大堆，丢弃全部过期条目。"""
        cutoff = t - self._window
        entries = []
        versions = self._version
        for source, times in self._times.items():
            prefix = self._prefix[source]
            idx = bisect_left(times, cutoff)
            q = prefix[-1] - prefix[idx]
            entries.append((-q, self._order[source], source, versions[source]))
        heapq.heapify(entries)
        self._heap = entries

    def _heap_best(self, t):
        """惰性最大堆选最强来源，堆顶用二分精确复核。

        堆条目可能因 (a) 该源后续 add 而版本过期，或 (b) 入堆后查询时刻的
        窗口边界移动使 Q 变化；两类条目都弹出，后者压入修正键。
        """
        heap = self._heap
        cutoff = t - self._window
        versions = self._version
        times_map = self._times
        prefix_map = self._prefix
        order_map = self._order
        while heap:
            neg_q, _order, source, version = heap[0]
            if version != versions.get(source, 0):
                heapq.heappop(heap)
                continue

            times = times_map[source]
            prefix = prefix_map[source]
            idx = bisect_left(times, cutoff)
            q = prefix[-1] - prefix[idx]
            if q == -neg_q:
                return source, q

            # 键相对当前窗口已过期：弹出旧条目并以精确 Q 压入修正条目。
            heapq.heappop(heap)
            heapq.heappush(heap, (-q, order_map[source], source, versions[source]))
        return None, 0.0

    def _scan_best(self, t):
        """全量精确扫描，返回 ``(最强来源, 其窗口 Q)``；平局取先出现者。"""
        cutoff = t - self._window
        best = None
        best_q = -1.0
        for source, times in self._times.items():
            prefix = self._prefix[source]
            idx = bisect_left(times, cutoff)
            q = prefix[-1] - prefix[idx]
            if q > best_q:
                best_q = q
                best = source
        return best, best_q if best is not None else 0.0
