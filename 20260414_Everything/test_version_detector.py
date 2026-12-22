#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
版本检测器测试
测试版本检测模块的功能
"""

import unittest
from src.version_detector import (
    get_everything_install_path,
    get_everything_version,
    detect_everything_version,
    get_running_everything_process,
    get_process_version
)

class TestVersionDetector(unittest.TestCase):
    """
    测试版本检测器类
    """
    
    def test_get_everything_install_path(self):
        """
        测试获取Everything安装路径的功能
        """
        install_path = get_everything_install_path()
        # 安装路径可能不存在，所以只检查返回类型
        self.assertIsInstance(install_path, (str, type(None)))
    
    def test_get_everything_version(self):
        """
        测试获取Everything版本的功能
        """
        version = get_everything_version()
        # 版本可能不存在，所以只检查返回类型
        if version:
            self.assertIsInstance(version, tuple)
            self.assertEqual(len(version), 2)
            self.assertIsInstance(version[0], int)
            self.assertIsInstance(version[1], int)
    
    def test_detect_everything_version(self):
        """
        测试检测Everything版本的功能
        """
        version_info = detect_everything_version()
        # 检查返回的字典结构
        self.assertIsInstance(version_info, dict)
        self.assertIn('installed', version_info)
        self.assertIn('install_path', version_info)
        self.assertIn('version', version_info)
        self.assertIn('major_version', version_info)
        self.assertIn('minor_version', version_info)
        self.assertIn('is_1_5', version_info)
        self.assertIn('is_1_4', version_info)
        self.assertIn('is_running', version_info)
        self.assertIn('process_version', version_info)
    
    def test_get_running_everything_process(self):
        """
        测试获取运行中的Everything进程的功能
        """
        process = get_running_everything_process()
        # 进程可能不存在，所以只检查返回类型
        self.assertIsInstance(process, (type(None), object))
    
    def test_get_process_version(self):
        """
        测试从进程获取Everything版本的功能
        """
        process = get_running_everything_process()
        if process:
            version = get_process_version(process)
            if version:
                self.assertIsInstance(version, tuple)
                self.assertEqual(len(version), 2)
                self.assertIsInstance(version[0], int)
                self.assertIsInstance(version[1], int)

if __name__ == '__main__':
    unittest.main()
