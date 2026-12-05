# cdpriority

## 题面（可直接粘贴）

冷却就绪只是前提：高优先级技能还要能抢占正在冷却的低优先级技能。构造参数 gcd 为正有限数公共冷却，否则抛 ValueError。add(skill, cooldown, prio) 登记返回是否成功，prio 为非负整数；cast(skill, t) 尝试释放返回是否成功；ready(skill, t) 返回是否可释放；usage(skill) 返回次数；preempted() 返回因抢占而延后的次数。边界：skill 空串、cooldown 非正、prio 为负、t 倒退、重复 add，都要给出确定行为；其中前四类抛 ValueError，重复 add 返回 False。硬性能：二十万次 cast 与 ready 交替执行总耗时不超过 250 毫秒；朴素做法每帧递减全部冷却，必然超时。结构性要求：必须维护「每技能冷却时间戳 + 当前锁定优先级 + GCD 时间戳」三张状态，判定只做常数次比较。领域约束：低优先级技能在冷却期内被高优先级抢占时，其冷却必须顺延一个 GCD，且计入 preempted()。 工作目录为仓库内的 cdpriority/。 验收：cd cdpriority && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd cdpriority && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
