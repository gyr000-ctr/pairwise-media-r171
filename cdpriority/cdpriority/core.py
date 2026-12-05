"""冷却就绪只是前提：高优先级技能还要能抢占正在冷却的低优先级技能。构造参数 gcd 为正有限数公共冷却，否则抛 ValueError。add(skill, cooldown, prio) 登记返回是否成功，prio 为非负整数；cast(skill, t) 尝试释放返回是否成功；ready(skill, t) 返回是否可释放；usage(skill) 返回次数；preempted() 返回因抢占而延后的次数。边界：skill 空串、cooldown 非正、prio 为负、t 倒退、重复 add，都要给出确定行为；其中前四类抛 ValueError，重复 add 返回 False。硬性能：二十万次 cast 与 ready 交替执行总耗时不超过 250 毫秒；朴素做法每帧递减全部冷却，必然超时。结构性要求：必须维护「每技能冷却时间戳 + 当前锁定优先级 + GCD 时间戳」三张状态，判定只做常数次比较。领域约束：低优先级技能在冷却期内被高优先级抢占时，其冷却必须顺延一个 GCD，且计入 preempted()。"""


class CdPriority:
    """冷却就绪只是前提：高优先级技能还要能抢占正在冷却的低优先级技能。构造参数 gcd 为正有限数公共冷却，否则抛 ValueError。add(skill, cooldown, prio) 登记返回是否成功，prio 为非负整数；cast(skill, t) 尝试释放返回是否成功；ready(skill, t) 返回是否可释放；usage(skill) 返回次数；preempted() 返回因抢占而延后的次数。边界：skill 空串、cooldown 非正、prio 为负、t 倒退、重复 add，都要给出确定行为；其中前四类抛 ValueError，重复 add 返回 False。硬性能：二十万次 cast 与 ready 交替执行总耗时不超过 250 毫秒；朴素做法每帧递减全部冷却，必然超时。结构性要求：必须维护「每技能冷却时间戳 + 当前锁定优先级 + GCD 时间戳」三张状态，判定只做常数次比较。领域约束：低优先级技能在冷却期内被高优先级抢占时，其冷却必须顺延一个 GCD，且计入 preempted()。"""

    def __init__(self, gcd):
        """构造"""
        raise NotImplementedError

    def add(self, skill, cooldown, prio):
        """登记"""
        raise NotImplementedError

    def cast(self, skill, t):
        """释放"""
        raise NotImplementedError

    def ready(self, skill, t):
        """是否就绪"""
        raise NotImplementedError

    def usage(self, skill):
        """次数"""
        raise NotImplementedError

    def preempted(self):
        """被抢占数"""
        raise NotImplementedError

