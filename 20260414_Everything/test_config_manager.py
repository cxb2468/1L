#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试配置文件管理功能
"""

import sys
import os
import json

# 添加src目录到Python路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from config_manager import ConfigManager

def test_config_manager():
    """
    测试配置文件管理功能
    """
    print("开始测试配置文件管理...")
    
    # 初始化配置管理器
    config_manager = ConfigManager()
    
    # 测试获取工具栏按钮配置
    print("\n测试获取工具栏按钮配置:")
    buttons = config_manager.get_toolbar_buttons()
    print(f"工具栏按钮数量: {len(buttons)}")
    for i, button in enumerate(buttons):
        print(f"按钮 {i+1}: {button['text']} - {button['search_query']}")
    
    # 测试获取窗口配置
    print("\n测试获取窗口配置:")
    window_config = config_manager.get_window_config()
    print(f"窗口配置: {window_config}")
    
    # 测试获取完整配置
    print("\n测试获取完整配置:")
    full_config = config_manager.get_config()
    print(f"完整配置包含键: {list(full_config.keys())}")
    
    # 测试配置文件是否创建
    config_file = os.path.join(os.path.dirname(__file__), "config", "config.json")
    print(f"\n配置文件是否存在: {os.path.exists(config_file)}")
    
    if os.path.exists(config_file):
        print("配置文件内容:")
        with open(config_file, 'r', encoding='utf-8') as f:
            content = f.read()
            print(content[:500] + "..." if len(content) > 500 else content)

if __name__ == "__main__":
    test_config_manager()
