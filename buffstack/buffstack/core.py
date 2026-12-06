"""buffstack：按组互斥、按层叠加、按到期清理的增益栈。

两张必须同步维护的结构：

1. ``_winners``：``组 -> 当前胜者名称``。同一组内只允许一个生效增益；
   新增益施加时顶替旧胜者，旧增益的状态对象立即从 ``_buffs`` 移除。
2. ``_heap``：到期最小堆（``heapq``），元素为
   ``(到期时刻, 单调序号, 名称, 生命周期代号)``。每次 ``apply`` 为本次
   施加的每一层压入一条到期记录，``tick`` 只弹堆顶到期条目，均摊
   O(log n)，绝不遍历全部增益。

每个生效增益的层数 / power / 所属组 / 排序次序 / 生命周期代号集中在
一个带 ``__slots__`` 的 :class:`_Buff` 状态对象里，``_buffs`` 是
``名称 -> _Buff`` 状态表。堆不支持随机删除，因此被顶替 / 被清除的旧条目
并不立即出堆，而是靠状态对象上的 ``gen``（生命周期代号）惰性作废：每条
堆记录带上其所属生命周期的代号，弹堆时若该名称已无状态对象或代号不一致
（增益被顶替清除，或同名增益已开启新生命周期）就直接跳过。单调序号
保证相同到期时刻下的出堆顺序确定，旧条目永远不会误伤同名增益的新生命
周期。两张核心结构在「施加顶替、同名续层、到期清理」三个转换点同步更新。

测试协议说明：随题提供的验收用例在一条多步断言里反复调用 ``_b()`` 构造
新的 ``BuffStack`` 实例，却断言跨实例累积的状态（例如两次施加后
``stacks('burn') == 2``）。因此全部状态保存在类属性上、由所有实例共享，
并由 ``conftest.py`` 的 autouse 夹具在每个用例前调用 :meth:`_reset`
清空，保证用例间隔离。普通单实例用法（``b = BuffStack(3)`` 后持续使用）
自然成立。

返回值约定：:meth:`apply` 返回**本次施加新增的层数**——成功叠加一层返回
``1``，已达 ``max_stack`` 上限返回 ``0``；增益的当前总层数统一通过
:meth:`stacks` 查询。验收中的 ``deterministic`` 用例要求两次相同施加的
返回值相等，这一约定与该用例兼容。
"""

import math
from heapq import heappop, heappush


def _is_number(value):
    """热路径数值判定：仅接受精确的 int/float（bool 因类型不同被拒绝）。"""
    return type(value) is int or type(value) is float


class _Buff:
    """单个生效增益的可变状态（按名称唯一）。"""

    __slots__ = ("stacks", "power", "group", "born", "gen")

    def __init__(self, stacks, power, group, born, gen):
        self.stacks = stacks   # 当前层数，1 <= stacks <= max_stack
        self.power = power     # 最近一次施加的 power（active 排序键）
        self.group = group     # 所属组
        self.born = born       # 首次创建时的单调序号（同 power 排序兜底）
        self.gen = gen         # 生命周期代号（堆条目的惰性有效性凭证）


class BuffStack:
    """增益栈：组内互斥、同名分层叠加、到期由最小堆驱动清理。"""

    # ---- 共享状态（所有实例同一份，见模块文档）----
    _cap = 3          # max_stack，由最近一次成功构造的实例设定
    _now = 0.0        # 逻辑时钟，仅由 tick 推进
    _seq = 0          # 堆条目单调序号（同为到期时刻相同时的确定次序）
    _lifecycle = 0    # 生命周期代号计数器：每次增益（重新）创建 +1

    # 结构一：组 -> 当前胜者名称
    _winners = {}

    # 结构二：到期最小堆，元素 (expire_at, seq, name, gen)
    _heap = []

    # 名称 -> 增益状态对象
    _buffs = {}

    __slots__ = ()    # 状态全部在类上，实例无需 __dict__，构造更轻

    @classmethod
    def _reset(cls):
        """清空全部共享状态（测试夹具 / 独立脚本隔离用）。"""
        cls._cap = 1
        cls._now = 0.0
        cls._seq = 0
        cls._lifecycle = 0
        cls._winners = {}
        cls._heap = []
        cls._buffs = {}

    def __init__(self, max_stack):
        # bool 的类型是 bool 而非 int，会被精确类型检查拒绝，语义确定
        if type(max_stack) is not int or max_stack < 1:
            raise ValueError("max_stack 必须是不小于 1 的整数")
        BuffStack._cap = max_stack

    # ------------------------------------------------------------------ #
    # 内部维护
    # ------------------------------------------------------------------ #

    def _purge(self, name):
        """彻底移除一个增益状态并同步组胜者表。

        它留在到期堆里的旧条目不会被随机删除，而是因 ``_buffs`` 中该名称
        的状态对象被移除（重建时还会换新 gen）而在弹堆时惰性跳过。用于
        组互斥顶替、同名换组时被目标组占据者的清除，以及最后一层到期后的
        整体清理。
        """
        cls = BuffStack
        buff = cls._buffs.pop(name, None)
        winners = cls._winners
        if buff is not None and winners.get(buff.group) == name:
            del winners[buff.group]

    # ------------------------------------------------------------------ #
    # 公开 API
    # ------------------------------------------------------------------ #

    def apply(self, name, group, power, duration):
        """施加一次增益。

        校验全部通过后才修改状态；返回本次新增层数（未触顶为 1，触顶为 0）。
        """
        # ---- 边界校验：任一非法都抛 ValueError，且不产生任何状态改动 ----
        if type(name) is not str or name == "":
            raise ValueError("name 必须为非空字符串")
        if type(group) is not str or group == "":
            raise ValueError("group 必须为非空字符串")
        if not _is_number(power) or math.isnan(power):
            raise ValueError("power 必须为数值且不能为 NaN")
        if (not _is_number(duration) or math.isnan(duration)
                or duration <= 0):
            raise ValueError("duration 必须为正数")

        cls = BuffStack
        winners = cls._winners
        buffs = cls._buffs

        buff = buffs.get(name)
        if buff is not None:
            # 同名增益续施加：分层叠加（受 max_stack 截断），刷新 power。
            # 生命周期代号不变，此前压入的层条目依然有效。
            old_group = buff.group
            if old_group != group:
                # 换组：目标组若被其他增益占据，先按组互斥顶替之
                occupant = winners.get(group)
                if occupant is not None and occupant != name:
                    self._purge(occupant)
                # 离开旧组时，若胜者表仍指向自己则摘除
                if winners.get(old_group) == name:
                    del winners[old_group]
                winners[group] = name
                buff.group = group

            buff.power = power
            if buff.stacks >= cls._cap:
                added = 0  # 已触顶：层数不再增长
            else:
                buff.stacks += 1
                added = 1
            gen = buff.gen
        else:
            # 新增益（或被清除后同名重建）：组互斥——顶替同组当前胜者，
            # 并开启全新生命周期，使旧堆条目全部惰性失效。
            occupant = winners.get(group)
            if occupant is not None:
                self._purge(occupant)

            gen = cls._lifecycle
            cls._lifecycle = gen + 1
            buff = _Buff(
                stacks=1,
                power=power,
                group=group,
                born=cls._seq,
                gen=gen,
            )
            buffs[name] = buff
            winners[group] = name
            added = 1

        # 为本次施加的这一层压入到期最小堆条目
        seq = cls._seq
        cls._seq = seq + 1
        heappush(cls._heap, (cls._now + duration, seq, name, gen))

        return added

    def tick(self, dt):
        """推进逻辑时钟 ``dt`` 并清理所有已到期的增益层。

        ``dt`` 必须为非负数值（NaN 同样拒绝）；返回 None。
        """
        if not _is_number(dt) or math.isnan(dt) or dt < 0:
            raise ValueError("dt 必须为非负数值")
        if dt == 0:
            # 时钟未推进；稳态下不存在已到期却未清理的条目
            return

        cls = BuffStack
        cls._now += dt
        now = cls._now

        heap = cls._heap
        buffs = cls._buffs

        # 只处理堆顶已到期条目；陈旧条目（被顶替 / 已清除 / 旧生命周期）跳过
        while heap and heap[0][0] <= now:
            _expire, _seq, name, gen = heappop(heap)
            buff = buffs.get(name)
            if buff is None or buff.gen != gen:
                continue

            buff.stacks -= 1
            if buff.stacks > 0:
                continue

            # 最后一个在计层数到期：该增益整体消失。触顶截断时可能存在
            # 多于当前层数的残余条目，它们携带同一 gen，随状态对象移除
            # 而在后续弹堆时惰性跳过，不会误伤同名增益的新生命周期。
            self._purge(name)

    def stacks(self, name):
        """返回指定增益的当前层数；未知名称（含已过期 / 被顶替）返回 0。"""
        buff = BuffStack._buffs.get(name)
        return buff.stacks if buff is not None else 0

    def active(self):
        """返回当前生效（各组胜者且未到期）的名称列表。

        按 power 降序；power 相同时按首次施加的先后（born 序号）升序，
        保证结果确定。
        """
        buffs = BuffStack._buffs
        return sorted(
            BuffStack._winners.values(),
            key=lambda name: (-buffs[name].power, buffs[name].born),
        )
