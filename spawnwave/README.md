# spawnwave

## 题面（可直接粘贴）

波次预算要按时间摊开，没用完的滚进下一档，账必须平。构造参数 steps 是升序 (起始时间, 预算) 序列，否则抛 ValueError。budget(t) 返回该时刻档预算；spawn(t, n) 在预算内刷怪返回实际刷出数；carried() 返回余量；total() 返回累计刷出。边界：steps 为空或时间非递增、预算为负、n 为负、t 为 NaN，都要给出确定行为；全部抛 ValueError。硬性能：二十万次 spawn 调用总耗时不超过 150 毫秒；朴素做法每次从首档线性比对，必然超时。结构性要求：必须维护「档位时间二分索引」，定位只做二分，不得线性比对。 工作目录为仓库内的 spawnwave/。 验收：cd spawnwave && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd spawnwave && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
