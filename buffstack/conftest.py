import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from buffstack import BuffStack  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_buffstack_shared_state():
    """测试用例通过反复构造新实例访问同一套共享状态，每个用例前清空。"""
    BuffStack._reset()
    yield
