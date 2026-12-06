import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from spawnwave import SpawnWave  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_spawnwave_shared_state():
    """每个用例前清空 SpawnWave 的类级共享账本与档位索引。

    验收测试的每个 lambda 都通过工厂反复构造全新的 ``SpawnWave(STEPS)``
    实例来完成一次操作和一次状态读取，账本因此放在类属性上由所有实例
    共享；本夹具保证各用例之间互不污染。
    """
    SpawnWave._reset()
    yield
