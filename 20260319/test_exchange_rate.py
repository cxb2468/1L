"""
测试汇率 API 可用性
"""
import requests

def test_exchange_rate_apis():
    """测试各个汇率 API 的可用性"""
    
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    })
    
    apis = [
        {
            "name": "exchangerate-api.com",
            "url": "https://api.exchangerate-api.com/v4/latest/USD",
            "timeout": 5
        },
        {
            "name": "open.er-api.com",
            "url": "https://open.er-api.com/v6/latest/USD",
            "timeout": 5
        }
    ]
    
    print("开始测试汇率 API...\n")
    
    for api in apis:
        print(f"测试：{api['name']}")
        print(f"URL: {api['url']}")
        
        try:
            timeout = api.get('timeout', 5)
            res = session.get(api['url'], timeout=timeout)
            res.raise_for_status()
            
            data = res.json()
            rate = data.get('rates', {}).get('CNY', 0)
            if rate:
                print(f"✅ 成功！汇率：{rate:.4f}")
                # 显示更新时间（如果有）
                if 'time_last_update_utc' in data:
                    print(f"   更新时间：{data['time_last_update_utc']}")
            else:
                print(f"❌ 获取失败，响应：{data}")
                    
        except Exception as e:
            print(f"❌ 失败：{e}")
        
        print("-" * 60 + "\n")
    
    print("\n建议：使用 exchangerate-api.com 或 open.er-api.com，这两个 API 稳定可靠。")

if __name__ == "__main__":
    test_exchange_rate_apis()
