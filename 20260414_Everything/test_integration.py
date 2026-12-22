#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
综合测试脚本
测试应用的功能和兼容性
"""

import sys
import os

# 添加src目录到Python路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from version_detector import detect_everything_version
from sdk_adapter import EverythingSDKAdapter
from config_manager import ConfigManager

def test_integration():
    """
    测试应用的功能和兼容性
    """
    print("开始综合测试...")
    
    # 测试版本检测
    print("\n1. 测试版本检测:")
    version_info = detect_everything_version()
    print(f"版本信息: {version_info}")
    
    # 测试配置管理
    print("\n2. 测试配置管理:")
    config_manager = ConfigManager()
    buttons = config_manager.get_toolbar_buttons()
    print(f"工具栏按钮数量: {len(buttons)}")
    window_config = config_manager.get_window_config()
    print(f"窗口配置: {window_config}")
    
    # 测试SDK适配器
    print("\n3. 测试SDK适配器:")
    sdk_adapter = EverythingSDKAdapter(version_info)
    print(f"SDK加载状态: {sdk_adapter.sdk_loaded}")
    print(f"Everything运行状态: {sdk_adapter.is_everything_running()}")
    
    # 测试搜索功能
    print("\n4. 测试搜索功能:")
    test_query = "*.py"
    results = sdk_adapter.search(test_query)
    print(f"搜索 '{test_query}' 结果数量: {len(results)}")
    if results:
        print("前3个结果:")
        for i, result in enumerate(results[:3]):
            print(f"{i+1}. {result}")
    
    # 测试运行状态管理
    print("\n5. 测试运行状态管理:")
    if not sdk_adapter.is_everything_running() and version_info['installed']:
        print("尝试启动Everything...")
        result = sdk_adapter.start_everything()
        print(f"启动结果: {result}")
    
    print("\n综合测试完成!")

if __name__ == "__main__":
    test_integration()
