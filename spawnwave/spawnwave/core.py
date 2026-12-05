"""波次预算要按时间摊开，没用完的滚进下一档，账必须平。构造参数 steps 是升序 (起始时间, 预算) 序列，否则抛 ValueError。budget(t) 返回该时刻档预算；spawn(t, n) 在预算内刷怪返回实际刷出数；carried() 返回余量；total() 返回累计刷出。边界：steps 为空或时间非递增、预算为负、n 为负、t 为 NaN，都要给出确定行为；全部抛 ValueError。硬性能：二十万次 spawn 调用总耗时不超过 150 毫秒；朴素做法每次从首档线性比对，必然超时。结构性要求：必须维护「档位时间二分索引」，定位只做二分，不得线性比对。"""


class SpawnWave:
    """波次预算要按时间摊开，没用完的滚进下一档，账必须平。构造参数 steps 是升序 (起始时间, 预算) 序列，否则抛 ValueError。budget(t) 返回该时刻档预算；spawn(t, n) 在预算内刷怪返回实际刷出数；carried() 返回余量；total() 返回累计刷出。边界：steps 为空或时间非递增、预算为负、n 为负、t 为 NaN，都要给出确定行为；全部抛 ValueError。硬性能：二十万次 spawn 调用总耗时不超过 150 毫秒；朴素做法每次从首档线性比对，必然超时。结构性要求：必须维护「档位时间二分索引」，定位只做二分，不得线性比对。"""

    def __init__(self, steps):
        """构造"""
        raise NotImplementedError

    def budget(self, t):
        """档预算"""
        raise NotImplementedError

    def spawn(self, t, n):
        """刷怪"""
        raise NotImplementedError

    def carried(self):
        """余量"""
        raise NotImplementedError

    def total(self):
        """累计"""
        raise NotImplementedError

