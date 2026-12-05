"""仇恨会随时间衰减：比较的是衰减后的当前值，不是历史总和。构造参数 window 与 halflife 为正有限数，margin 为非负有限数，否则抛 ValueError。add(source, amount, t) 累加并返回该源当前衰减后仇恨；target(t) 返回当前锁定目标；peak(source, t) 返回该源当前值；switches() 返回切换次数。边界：source 为空串、amount 非正、t 倒退、t 为 NaN、halflife 为 0，都要给出确定行为；全部抛 ValueError。硬性能：十万次 add 分散在两百来源并各查一次 target 总耗时不超过 250 毫秒；朴素做法每次重扫窗口，必然超时。结构性要求：必须维护「每源上次更新时刻 + 当前值」两张结构，衰减在读取时按时间差一次算出。领域约束：任意 t 下峰值必须等于 sum(amount_i * 0.5 ** ((t - t_i) / halflife))，超过 window 的贡献计为 0。"""


class ThreatDecay:
    """仇恨会随时间衰减：比较的是衰减后的当前值，不是历史总和。构造参数 window 与 halflife 为正有限数，margin 为非负有限数，否则抛 ValueError。add(source, amount, t) 累加并返回该源当前衰减后仇恨；target(t) 返回当前锁定目标；peak(source, t) 返回该源当前值；switches() 返回切换次数。边界：source 为空串、amount 非正、t 倒退、t 为 NaN、halflife 为 0，都要给出确定行为；全部抛 ValueError。硬性能：十万次 add 分散在两百来源并各查一次 target 总耗时不超过 250 毫秒；朴素做法每次重扫窗口，必然超时。结构性要求：必须维护「每源上次更新时刻 + 当前值」两张结构，衰减在读取时按时间差一次算出。领域约束：任意 t 下峰值必须等于 sum(amount_i * 0.5 ** ((t - t_i) / halflife))，超过 window 的贡献计为 0。"""

    def __init__(self, window, halflife, margin):
        """构造"""
        raise NotImplementedError

    def add(self, source, amount, t):
        """累加"""
        raise NotImplementedError

    def target(self, t):
        """当前目标"""
        raise NotImplementedError

    def peak(self, source, t):
        """当前值"""
        raise NotImplementedError

    def switches(self):
        """切换数"""
        raise NotImplementedError
