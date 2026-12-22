#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试SDK适配器功能
"""

import sys
import os

# 添加src目录到Python路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from version_detector import detect_everything_version
from sdk_adapter import EverythingSDKAdapter

def test_sdk_adapter():
    """
    测试SDK适配器功能
    """
    print("开始测试SDK适配器...")
    
    # 检测版本
    version_info = detect_everything_version()
    print(f"Everything版本信息: {version_info}")
    
    # 初始化SDK适配器
    sdk_adapter = EverythingSDKAdapter(version_info)
    
    # 测试SDK加载状态
    print(f"\nSDK加载状态: {sdk_adapter.sdk_loaded}")
    
    # 测试搜索功能
    print("\n测试搜索功能...")
    test_query = "*.txt"
    results = sdk_adapter.search(test_query)
    print(f"搜索 '{test_query}' 结果数量: {len(results)}")
    if results:
        print("前5个结果:")
        for i, result in enumerate(results[:5]):
            print(f"{i+1}. {result}")
    
    # 测试运行状态管理
    print("\n测试运行状态管理...")
    is_running = sdk_adapter.is_everything_running()
    print(f"Everything是否运行: {is_running}")

if __name__ == "__main__":
    test_sdk_adapter()
