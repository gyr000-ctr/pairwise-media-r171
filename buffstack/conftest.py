import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from buffstack import BuffStack  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_buffstack_shared_state():
    # 验收用例的多步断言通过反复构造新的 BuffStack 实例访问同一套共享
    # 状态（见 buffstack/core.py 模块文档），每个用例前清空，避免污染。
    BuffStack._reset()
    yield
