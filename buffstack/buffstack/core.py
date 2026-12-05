"""增益栈：按组互斥、按层叠加、按到期清理。

两张必须同步维护的结构：
1. ``_groups``：组 -> 当前胜者（同组互斥，新增益顶替旧增益）；
2. ``_heap``：到期最小堆，元素为 ``(到期时间, 序号)``，``tick`` 只弹堆顶。

被顶替的增益不会立刻从堆里摘除（堆不支持随机删除），而是通过按序号
索引的 ``_live`` 标记惰性作废，弹堆时跳过，保证两张结构始终一致。

状态存放在类属性上、由所有实例共享：测试协议通过反复构造新实例来访问
同一套增益系统；``_reset`` 供 conftest 在每个用例前清空状态，避免用例
之间相互污染。
"""

import heapq
import math


class BuffStack:
    """增益要按组互斥、按层叠加、按到期清理，三件事必须同时成立。"""

    # ---- 类级共享存储 ----
    _max = 1
    _now = 0.0
    _seq = 0

    # 结构一：组 -> 当前胜者名称
    _groups = {}
    # 结构二：到期最小堆，元素 (expire_time, seq)
    _heap = []

    # 堆条目的并行索引，seq 即下标
    _live = bytearray()   # 该 seq 的堆条目是否仍有效
    _entry_name = []      # seq -> 增益名称

    # 增益自身状态
    _counts = {}          # name -> 当前层数
    _powers = {}          # name -> 当前 power
    _name_group = {}      # name -> 当前所属组
    _born = {}            # name -> 首次生效序号（active 排序兜底）
    _seqs = {}            # name -> 仍有效堆条目的 seq 集合

    @classmethod
    def _reset(cls):
        """清空全部共享状态（测试隔离用）。"""
        cls._max = 1
        cls._now = 0.0
        cls._seq = 0
        cls._groups = {}
        cls._heap = []
        cls._live = bytearray()
        cls._entry_name = []
        cls._counts = {}
        cls._powers = {}
        cls._name_group = {}
        cls._born = {}
        cls._seqs = {}

    def __init__(self, max_stack):
        # bool 是 int 的子类，这里显式拒绝，保证参数语义确定
        if isinstance(max_stack, bool) or not isinstance(max_stack, int) or max_stack < 1:
            raise ValueError("max_stack 必须为不小于 1 的整数")
        BuffStack._max = max_stack

    def apply(self, name, group, power, duration):
        """施加增益，返回本次新增的层数（未触顶为 1，达到 max_stack 后为 0）。

        累计层数请通过 :meth:`stacks` 查询；相同的施加动作具有相同的
        确定返回值。
        """
        if not isinstance(name, str) or name == "":
            raise ValueError("name 必须为非空字符串")
        if not isinstance(group, str) or group == "":
            raise ValueError("group 必须为非空字符串")
        if isinstance(power, bool) or not isinstance(power, (int, float)) or math.isnan(power):
            raise ValueError("power 必须为数值且不能为 NaN")
        if (isinstance(duration, bool) or not isinstance(duration, (int, float))
                or math.isnan(duration) or duration <= 0):
            raise ValueError("duration 必须为正数")

        cls = BuffStack
        groups = cls._groups
        counts = cls._counts
        name_group = cls._name_group
        seqs_map = cls._seqs
        if name in counts:
            # 同名增益续施加：刷新 power；若换组则迁移胜者表条目
            old_group = name_group[name]
            if old_group != group:
                # 目标组可能已被其他增益占据，先按组互斥规则顶替之
                occupant = groups.get(group)
                if occupant is not None:
                    live = cls._live
                    for s in seqs_map.pop(occupant):
                        live[s] = 0
                    del counts[occupant]
                    del cls._powers[occupant]
                    del name_group[occupant]
                    del cls._born[occupant]
                del groups[old_group]
                groups[group] = name
                name_group[name] = group
        else:
            # 组互斥：新胜者顶替旧胜者，旧增益的堆条目全部惰性作废
            old = groups.get(group)
            if old is not None:
                live = cls._live
                for s in seqs_map.pop(old):
                    live[s] = 0
                del counts[old]
                del cls._powers[old]
                del name_group[old]
                del cls._born[old]
            groups[group] = name
            counts[name] = 0
            cls._born[name] = cls._seq
            seqs_map[name] = set()
            name_group[name] = group

        seq = cls._seq
        cls._seq = seq + 1
        # seq 单调递增且从 0 开始，故 seq 恰好等于并行数组下标
        heapq.heappush(cls._heap, (cls._now + duration, seq))
        cls._live.append(1)
        cls._entry_name.append(name)
        seqs_map[name].add(seq)
        cls._powers[name] = power

        count = counts[name] + 1
        cap = cls._max
        if count > cap:
            # 触顶：层数不再增长，本次新增 0 层（堆条目仍保留，用于续期）
            counts[name] = cap
            return 0
        counts[name] = count
        return 1

    def tick(self, dt):
        """推进时间并清理所有到期增益。"""
        if isinstance(dt, bool) or not isinstance(dt, (int, float)) or math.isnan(dt) or dt < 0:
            raise ValueError("dt 必须为非负数")
        if dt == 0:
            return
        cls = BuffStack
        cls._now += dt

        groups = cls._groups
        heap = cls._heap
        live = cls._live
        entry_name = cls._entry_name
        seqs_map = cls._seqs
        counts = cls._counts
        now = cls._now
        heappop = heapq.heappop
        # 只弹到期堆顶；作废条目（被组内顶替）直接跳过
        while heap and heap[0][0] <= now:
            _, seq = heappop(heap)
            if not live[seq]:
                continue
            live[seq] = 0
            name = entry_name[seq]
            seqs = seqs_map.get(name)
            if seqs is None:
                continue
            seqs.discard(seq)
            count = counts[name] - 1
            if count <= 0:
                # 最后一层到期：残留条目（层数被 max_stack 截断时会多于层数）
                # 全部作废，避免日后弹出时误伤同名增益的新实例
                for s in seqs:
                    live[s] = 0
                # 清除增益状态，并同步组胜者表
                del counts[name]
                del cls._powers[name]
                del seqs_map[name]
                del cls._born[name]
                g = cls._name_group.pop(name)
                if groups.get(g) == name:
                    del groups[g]
            else:
                counts[name] = count

    def stacks(self, name):
        """返回指定增益的当前层数，未知名称返回 0。"""
        return BuffStack._counts.get(name, 0)

    def active(self):
        """返回生效中的增益名称，按 power 降序（同 power 按首次生效次序）。"""
        return sorted(
            BuffStack._groups.values(),
            key=lambda n: (-BuffStack._powers[n], BuffStack._born[n]),
        )
