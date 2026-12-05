# buffstack

## 题面（可直接粘贴）

增益要按组互斥、按层叠加、按到期清理，三件事必须同时成立。构造参数 max_stack 为不小于 1 的整数，否则抛 ValueError。apply(name, group, power, duration) 施加增益返回层数；tick(dt) 推进并清理到期；stacks(name) 返回层数；active() 返回生效名称按 power 降序。边界：name 或 group 空串、duration 非正、power 为 NaN、dt 为负，都要给出确定行为；全部抛 ValueError。硬性能：十万次 apply 与 tick 交替执行总耗时不超过 250 毫秒；朴素做法每次遍历全部增益，必然超时。结构性要求：必须维护「组→当前胜者」表与「到期最小堆」两张结构，两者同步更新。 工作目录为仓库内的 buffstack/。 验收：cd buffstack && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd buffstack && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
