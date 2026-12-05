import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from spawnwave import SpawnWave  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_spawnwave_shared_state():
    """测试通过反复构造新的 SpawnWave 实例访问同一套共享波次账本。

    每个用例开始前清空类级共享状态（档位索引与账本计数），
    避免用例之间通过共享账本相互污染。
    """
    SpawnWave._reset()
    yield
