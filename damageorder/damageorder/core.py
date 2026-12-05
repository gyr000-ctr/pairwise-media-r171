"""同样的护甲与护盾，先结算哪个顺序，结果不同；必须两种顺序都能算并报出差值。构造参数 无；armor(flat, pct) 设定护甲返回是否成功。push_shield(amount) 入队护盾返回是否成功；hit(raw, order) 按顺序结算返回 (实伤, 吸收)，order 只接受 armor_first 与 shield_first；delta(raw) 返回两种顺序的实伤差；shield_left() 返回剩余护盾。边界：flat 或 pct 越界或为负、amount 非正、raw 为负、order 非法、raw 为 NaN，都要给出确定行为；全部抛 ValueError。硬性能：十万次 hit 与 push_shield 交替执行总耗时不超过 200 毫秒；朴素做法每次遍历全部护盾，必然超时。结构性要求：必须维护「护盾 FIFO 队列 + 队首残余」两张结构，两种顺序共用同一队列。领域约束：armor_first 与 shield_first 在护盾足够且护甲非零时必须给出不同的实伤，delta(raw) 必须等于两者之差。"""


class DamageOrder:
    """同样的护甲与护盾，先结算哪个顺序，结果不同；必须两种顺序都能算并报出差值。构造参数 无；armor(flat, pct) 设定护甲返回是否成功。push_shield(amount) 入队护盾返回是否成功；hit(raw, order) 按顺序结算返回 (实伤, 吸收)，order 只接受 armor_first 与 shield_first；delta(raw) 返回两种顺序的实伤差；shield_left() 返回剩余护盾。边界：flat 或 pct 越界或为负、amount 非正、raw 为负、order 非法、raw 为 NaN，都要给出确定行为；全部抛 ValueError。硬性能：十万次 hit 与 push_shield 交替执行总耗时不超过 200 毫秒；朴素做法每次遍历全部护盾，必然超时。结构性要求：必须维护「护盾 FIFO 队列 + 队首残余」两张结构，两种顺序共用同一队列。领域约束：armor_first 与 shield_first 在护盾足够且护甲非零时必须给出不同的实伤，delta(raw) 必须等于两者之差。"""

    def armor(self, flat, pct):
        """设定护甲"""
        raise NotImplementedError

    def push_shield(self, amount):
        """入队护盾"""
        raise NotImplementedError

    def hit(self, raw, order):
        """结算"""
        raise NotImplementedError

    def delta(self, raw):
        """差值"""
        raise NotImplementedError

    def shield_left(self):
        """剩余护盾"""
        raise NotImplementedError

