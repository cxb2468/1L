"""
校务管理系统 - API测试脚本
用于测试所有API接口是否正常工作
"""
import requests
import json

BASE_URL = "http://localhost:8000"

def test_login():
    """测试登录"""
    print("=" * 50)
    print("测试1: 用户登录")
    print("=" * 50)
    
    response = requests.post(f"{BASE_URL}/login", data={
        "username": "admin",
        "password": "123456"
    })
    
    if response.status_code == 200:
        data = response.json()
        print(f"✓ 登录成功")
        print(f"  Token: {data['access_token'][:50]}...")
        print(f"  用户名: {data['username']}")
        print(f"  权限: {data['permission']}")
        return data['access_token']
    else:
        print(f"✗ 登录失败: {response.text}")
        return None

def test_dashboard(token):
    """测试仪表盘统计"""
    print("\n" + "=" * 50)
    print("测试2: 获取仪表盘统计数据")
    print("=" * 50)
    
    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(f"{BASE_URL}/dashboard/stats", headers=headers)
    
    if response.status_code == 200:
        stats = response.json()
        print(f"✓ 获取成功")
        for key, value in stats.items():
            print(f"  {key}: {value}")
    else:
        print(f"✗ 获取失败: {response.text}")

def test_list_classes(token):
    """测试班级列表"""
    print("\n" + "=" * 50)
    print("测试3: 获取班级列表")
    print("=" * 50)
    
    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(f"{BASE_URL}/classes/", headers=headers)
    
    if response.status_code == 200:
        classes = response.json()
        print(f"✓ 获取成功，共 {len(classes)} 个班级")
        for cls in classes:
            print(f"  - {cls['所在班级']} (班主任: {cls.get('班主任', '未设置')})")
    else:
        print(f"✗ 获取失败: {response.text}")

def test_create_student(token):
    """测试添加学生"""
    print("\n" + "=" * 50)
    print("测试4: 添加学生")
    print("=" * 50)
    
    headers = {"Authorization": f"Bearer {token}"}
    student_data = {
        "学号": 2026001,
        "姓名": "张三",
        "性别": "男",
        "所在班级": "一年级1班",
        "联系电话": "13800138000",
        "民族": "汉族",
        "家长A": "父亲",
        "家长A姓名": "张父"
    }
    
    response = requests.post(f"{BASE_URL}/students/", 
                            json=student_data, 
                            headers=headers)
    
    if response.status_code == 200:
        print(f"✓ 添加成功: {response.json()}")
        return True
    else:
        print(f"✗ 添加失败: {response.text}")
        return False

def test_list_students(token):
    """测试学生列表"""
    print("\n" + "=" * 50)
    print("测试5: 获取学生列表")
    print("=" * 50)
    
    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(f"{BASE_URL}/students/", headers=headers)
    
    if response.status_code == 200:
        students = response.json()
        print(f"✓ 获取成功，共 {len(students)} 个学生")
        for s in students[:5]:  # 只显示前5个
            print(f"  - {s['学号']} {s['姓名']} ({s['所在班级']})")
        if len(students) > 5:
            print(f"  ... 还有 {len(students) - 5} 个学生")
    else:
        print(f"✗ 获取失败: {response.text}")

def test_wage_config(token):
    """测试工资配置"""
    print("\n" + "=" * 50)
    print("测试6: 获取工资表配置")
    print("=" * 50)
    
    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(f"{BASE_URL}/wages/config/1", headers=headers)
    
    if response.status_code == 200:
        config = response.json()
        print(f"✓ 获取成功")
        print(f"  标题: {config['标题']}")
        print(f"  项目: {config['项目1名称']}, {config['项目2名称']}, ...")
    else:
        print(f"✗ 获取失败: {response.text}")

def main():
    """运行所有测试"""
    print("\n")
    print("╔" + "=" * 48 + "╗")
    print("║" + " " * 10 + "校务管理系统 API 测试工具" + " " * 12 + "║")
    print("╚" + "=" * 48 + "╝")
    print()
    
    # 测试登录
    token = test_login()
    if not token:
        print("\n❌ 登录失败，终止测试")
        return
    
    # 执行其他测试
    tests = [
        test_dashboard,
        test_list_classes,
        test_create_student,
        test_list_students,
        test_wage_config
    ]
    
    for test_func in tests:
        try:
            test_func(token)
        except Exception as e:
            print(f"\n✗ 测试异常: {str(e)}")
    
    print("\n" + "=" * 50)
    print("测试完成！")
    print("=" * 50)

if __name__ == "__main__":
    try:
        main()
    except requests.exceptions.ConnectionError:
        print("\n❌ 无法连接到服务器，请确保服务器已启动")
        print("   运行命令: python main.py")
    except KeyboardInterrupt:
        print("\n\n测试被用户中断")
