#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
资源管理器测试
测试资源文件管理模块的功能
"""

import os
import unittest
from src.resource_manager import ResourceManager

class TestResourceManager(unittest.TestCase):
    """
    测试资源管理器类
    """
    
    def setUp(self):
        """
        测试前的准备工作
        """
        self.manager = ResourceManager()
    
    def test_ensure_directories(self):
        """
        测试确保目录存在的功能
        """
        # 检查资源目录是否存在
        self.assertTrue(os.path.exists(self.manager.resources_dir))
        self.assertTrue(os.path.exists(self.manager.dll_dir))
    
    def test_copy_dll_files(self):
        """
        测试复制DLL文件的功能
        """
        # 执行复制
        result = self.manager.copy_dll_files()
        # 检查是否成功
        self.assertTrue(result)
        # 检查DLL文件是否存在
        dll_1_4 = self.manager.get_dll_path('1.4')
        dll_1_5 = self.manager.get_dll_path('1.5')
        self.assertIsNotNone(dll_1_4)
        self.assertIsNotNone(dll_1_5)
        self.assertTrue(os.path.exists(dll_1_4))
        self.assertTrue(os.path.exists(dll_1_5))
    
    def test_get_dll_path(self):
        """
        测试获取DLL路径的功能
        """
        # 测试1.4版本DLL路径
        dll_1_4 = self.manager.get_dll_path('1.4')
        self.assertIsNotNone(dll_1_4)
        self.assertTrue(os.path.exists(dll_1_4))
        # 测试1.5版本DLL路径
        dll_1_5 = self.manager.get_dll_path('1.5')
        self.assertIsNotNone(dll_1_5)
        self.assertTrue(os.path.exists(dll_1_5))
        # 测试不支持的版本
        invalid_dll = self.manager.get_dll_path('2.0')
        self.assertIsNone(invalid_dll)
    
    def test_get_resource_path(self):
        """
        测试获取资源路径的功能
        """
        # 测试不存在的资源
        non_existent = self.manager.get_resource_path('non_existent.txt')
        self.assertIsNone(non_existent)

if __name__ == '__main__':
    unittest.main()
