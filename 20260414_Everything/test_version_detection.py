#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试Everything版本检测功能
"""

import sys
import os

# 添加src目录到Python路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from version_detector import detect_everything_version

def test_version_detection():
    """
    测试版本检测功能
    """
    print("开始测试Everything版本检测...")
    
    version_info = detect_everything_version()
    
    print("版本检测结果:")
    print(f"已安装: {version_info['installed']}")
    print(f"安装路径: {version_info['install_path']}")
    print(f"版本: {version_info['version']}")
    print(f"主版本: {version_info['major_version']}")
    print(f"次版本: {version_info['minor_version']}")
    print(f"是否1.5版: {version_info['is_1_5']}")
    print(f"是否1.4版: {version_info['is_1_4']}")
    
    if version_info['installed']:
        print("OK Everything已安装")
    else:
        print("ERROR Everything未安装")

if __name__ == "__main__":
    test_version_detection()
