import pandas as pd

# 测试读取CSV文件并提取名称列
df = pd.read_csv('InstalledApps_All.csv', header=None)

# 从CSV内容可以看到第一列是名称列
names = df.iloc[:, 0].dropna().astype(str).tolist()
result = ','.join(names)

print(f'成功提取 {len(names)} 个名称')
print('前5个名称示例:')
for i, name in enumerate(names[:5]):
    print(f'{i+1}. {name}')

print('\n全部名称用逗号连接:')
print(result)