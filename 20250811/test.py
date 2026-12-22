import sys
import os
import json
import time
import hashlib

sys.stdout.reconfigure(encoding='utf-8')

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from main import (
    MachineIDGenerator,
    id,
    protected_id,
    MachineIDError,
    MachineIDNotFound,
    PlatformNotSupported,
    validate_machine_id,
    format_id,
    CacheManager,
)

def test_basic_functionality():
    print("=== 基本功能测试 ===")

    try:
        machine_id = id()
        print(f"机器ID: {machine_id}")
        print(f"ID长度: {len(machine_id)}")
        print(f"ID有效性: {validate_machine_id(machine_id)}")

        protected = protected_id("test_app")
        print(f"受保护ID: {protected}")
        print(f"受保护ID长度: {len(protected)}")

        return True

    except Exception as e:
        print(f"基本功能测试失败: {e}")
        return False

def test_strategies():
    print("\n=== 策略测试 ===")

    generator = MachineIDGenerator()
    strategies = ["auto", "system", "hardware", "hybrid"]
    results = {}

    for strategy in strategies:
        try:
            start_time = time.time()
            machine_id = generator.generate(strategy=strategy)
            end_time = time.time()

            results[strategy] = {
                "id": machine_id,
                "time": end_time - start_time,
                "valid": validate_machine_id(machine_id),
            }

            print(
                f"{strategy:8} | {machine_id[:32]}... | {end_time - start_time:.3f}s | {'✓' if results[strategy]['valid'] else '✗'}"
            )

        except Exception as e:
            print(f"{strategy:8} | 失败: {e}")
            results[strategy] = {"error": str(e)}

    success_count = sum(
        1 for r in results.values() if isinstance(r, dict) and r.get("valid", False)
    )
    return success_count > 0

def test_formats():
    print("\n=== 格式测试 ===")

    try:
        machine_id = id()
        formats = ["raw", "uuid", "md5", "sha256"]

        for fmt in formats:
            formatted = format_id(machine_id, fmt)
            print(f"{fmt:6} | {formatted}")

        return True

    except Exception as e:
        print(f"格式测试失败: {e}")
        return False

def test_caching():
    print("\n=== 缓存测试 ===")

    try:
        generator = MachineIDGenerator()

        generator.clear_cache()

        start_time = time.time()
        id1 = generator.generate(strategy="auto", format_type="raw")
        time1 = time.time() - start_time

        start_time = time.time()
        id2 = generator.generate(strategy="auto", format_type="raw")
        time2 = time.time() - start_time

        print(f"无缓存: {time1:.4f}s")
        print(f"缓存命中: {time2:.4f}s")
        print(f"ID一致性: {id1 == id2}")

        stats = generator.get_cache_stats()
        print(f"缓存统计: {json.dumps(stats, indent=2, ensure_ascii=False)}")

        generator.clear_cache()
        cleared_stats = generator.get_cache_stats()
        print(f"清除缓存后条目数: {cleared_stats.get('memory_entries', 'N/A')}")

        return True

    except Exception as e:
        print(f"缓存测试失败: {e}")
        return False

def test_configuration():
    print("\n=== 配置管理测试 ===")

    try:
        custom_config = {
            "strategy": "system",
            "format": "sha256",
            "cache": {"enabled": True, "ttl": 1800, "file_cache": False},
            "security": {"protected": True, "app_id": "test_app"},
        }

        generator = MachineIDGenerator(custom_config)

        machine_id = generator.generate()
        print(f"自定义配置生成ID: {machine_id[:32]}...")
        print(f"ID长度: {len(machine_id)}")

        return True

    except Exception as e:
        print(f"配置管理测试失败: {e}")
        return False

def test_error_handling():
    print("\n=== 错误处理测试 ===")

    try:
        generator = MachineIDGenerator({"fallback": {"enabled": False}})
        try:
            generator.generate(strategy="invalid")
            print("错误: 应该抛出异常")
            return False
        except ValueError:
            print("✓ 无效策略正确抛出异常")
        except Exception as e:
            print(f"抛出了错误类型的异常: {type(e)} - {e}")
            return False

        try:
            format_id("test", "invalid_format")
            print("错误: 应该抛出异常")
            return False
        except ValueError:
            print("✓ 无效格式正确抛出异常")
        except Exception as e:
            print(f"抛出了错误类型的异常: {type(e)} - {e}")
            return False

        return True

    except Exception as e:
        print(f"错误处理测试失败: {e}")
        return False

def test_protected_ids():
    print("\n=== 受保护ID测试 ===")

    try:
        app_id = "test_application"

        protected1 = protected_id(app_id, strategy="auto")
        print(f"函数接口生成的受保护ID: {protected1}")

        generator = MachineIDGenerator()
        protected2 = generator.generate(
            strategy="auto", format_type="raw", app_id=app_id
        )
        print(f"类接口生成的受保护ID: {protected2}")

        print(f"两种方式结果一致: {protected1 == protected2}")

        print(f"受保护ID长度: {len(protected1)} (应为64)")

        return len(protected1) == 64

    except Exception as e:
        print(f"受保护ID测试失败: {e}")
        return False

def test_cache_manager():
    print("\n=== 缓存管理器测试 ===")

    try:
        cache_config = {
            "enabled": True,
            "ttl": 2,
            "file_cache": False,
            "max_entries": 5,
        }
        cache = CacheManager(cache_config)

        cache.set("test_key", "test_value")
        value = cache.get("test_key")
        print(f"缓存读写测试: {value == 'test_value'}")

        cache.delete("test_key")
        value = cache.get("test_key")
        print(f"缓存删除测试: {value is None}")

        cache.set("expiring_key", "expiring_value")
        time.sleep(3)
        value = cache.get("expiring_key")
        print(f"缓存过期测试: {value is None}")

        cache.clear()
        stats = cache.get_stats()
        print(f"缓存清理后条目数: {stats.get('memory_entries', 'N/A')}")

        return True

    except Exception as e:
        print(f"缓存管理器测试失败: {e}")
        return False

def test_format_functions():
    print("\n=== 格式化函数测试 ===")

    try:
        test_id = "abcd-1234-ef56-7890"

        raw = format_id(test_id, "raw")
        uuid_fmt = format_id(test_id, "uuid")
        md5_fmt = format_id(test_id, "md5")
        sha256_fmt = format_id(test_id, "sha256")

        print(f"原始: {raw}")
        print(f"UUID: {uuid_fmt}")
        print(f"MD5:  {md5_fmt}")
        print(f"SHA256: {sha256_fmt[:32]}...")

        print(f"UUID长度: {len(uuid_fmt)} (应为36)")
        print(f"MD5长度: {len(md5_fmt)} (应为32)")
        print(f"SHA256长度: {len(sha256_fmt)} (应为64)")

        return True

    except Exception as e:
        print(f"格式化函数测试失败: {e}")
        return False

def test_validation_function():
    print("\n=== 验证函数测试 ===")

    try:
        valid_ids = [
            "abcd1234ef567890",
            "a1b2c3d4-e5f6-7890-1234-567890abcdef",
            hashlib.sha256(b"test").hexdigest(),
        ]

        invalid_ids = [
            "",
            "   ",
            "unknown",
            "null",
            "default",
            "0000",
        ]

        print("有效ID测试:")
        for vid in valid_ids:
            result = validate_machine_id(vid)
            print(f"  {vid[:20]:20} ... {result}")

        print("无效ID测试:")
        for iid in invalid_ids:
            result = validate_machine_id(iid)
            print(f"  {repr(iid):20} ... {result}")

        valid_results = all(validate_machine_id(vid) for vid in valid_ids)
        invalid_results = all(not validate_machine_id(iid) for iid in invalid_ids)

        print(f"有效ID测试通过: {valid_results}")
        print(f"无效ID测试通过: {invalid_results}")

        return valid_results and invalid_results

    except Exception as e:
        print(f"验证函数测试失败: {e}")
        return False

def run_all_tests():
    print("机器标识符生成器综合测试")
    print("=" * 50)

    tests = [
        ("基本功能", test_basic_functionality),
        ("策略测试", test_strategies),
        ("格式测试", test_formats),
        ("缓存测试", test_caching),
        ("配置管理", test_configuration),
        ("错误处理", test_error_handling),
        ("受保护ID", test_protected_ids),
        ("缓存管理器", test_cache_manager),
        ("格式化函数", test_format_functions),
        ("验证函数", test_validation_function),
    ]

    results = {}
    for test_name, test_func in tests:
        try:
            print(f"\n开始测试: {test_name}")
            result = test_func()
            results[test_name] = result
            print(f"{test_name}测试结果: {'✓ 通过' if result else '✗ 失败'}")
        except Exception as e:
            print(f"{test_name}测试出现异常: {e}")
            results[test_name] = False

    print("\n" + "=" * 50)
    print("测试结果汇总:")
    for test_name, result in results.items():
        status = "✓ 通过" if result else "✗ 失败"
        print(f"  {test_name:15} | {status}")

    passed = sum(1 for r in results.values() if r)
    total = len(results)
    print(f"\n总计: {passed}/{total} 个测试通过")

    return passed == total

if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)