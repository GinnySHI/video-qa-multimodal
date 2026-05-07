"""
配置模块测试
"""

import pytest
from src.config import Settings


def test_settings_initialization():
    """测试配置初始化"""
    settings = Settings()
    assert settings is not None


def test_settings_get_default():
    """测试获取配置默认值"""
    settings = Settings()
    value = settings.get("nonexistent.key", "default_value")
    assert value == "default_value"
