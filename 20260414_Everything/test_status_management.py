#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试Everything运行状态管理功能
"""

import sys
import os
import time

# 添加src目录到Python路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from version_detector import detect_everything_version
from sdk_adapter import EverythingSDKAdapter

def test_status_management():
    """
    测试运行状态管理功能
    """
    print("开始测试Everything运行状态管理...")
    
    # 检测版本
    version_info = detect_everything_version()
    print(f"Everything版本信息: {version_info}")
    
    # 初始化SDK适配器
    sdk_adapter = EverythingSDKAdapter(version_info)
    
    # 测试运行状态检测
    print("\n测试运行状态检测:")
    is_running = sdk_adapter.is_everything_running()
    print(f"Everything是否运行: {is_running}")
    
    # 测试启动功能
    if not is_running and version_info['installed']:
        print("\n测试启动Everything...")
        result = sdk_adapter.start_everything()
        print(f"启动结果: {result}")
        
        # 等待一段时间后再次检测
        time.sleep(2)
        is_running = sdk_adapter.is_everything_running()
        print(f"启动后Everything是否运行: {is_running}")
    
    # 测试最小化功能
    if is_running:
        print("\n测试最小化Everything窗口...")
        sdk_adapter.minimize_everything()
        print("已尝试最小化Everything窗口")
        
        # 测试发送到托盘功能
        print("\n测试发送Everything到系统托盘...")
        sdk_adapter.send_to_tray()
        print("已尝试发送Everything到系统托盘")

if __name__ == "__main__":
    test_status_management()
