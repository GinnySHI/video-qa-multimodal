# OpenAI API 配置指南

本指南将帮助你获取和配置OpenAI API密钥，以便使用GPT-4V进行多模态问答。

---

## 🔑 获取OpenAI API密钥

### 步骤1: 注册OpenAI账户

1. 访问 [OpenAI官网](https://platform.openai.com/)
2. 点击 "Sign up" 注册账户
3. 验证邮箱地址
4. 完成账户设置

### 步骤2: 获取API密钥

1. 登录后，访问 [API Keys页面](https://platform.openai.com/api-keys)
2. 点击 "Create new secret key"
3. 给密钥起个名字（如 "multimodal-video-qa"）
4. 复制生成的API密钥（格式：`sk-...`）
5. **重要**: 立即保存密钥，页面关闭后无法再次查看

### 步骤3: 充值账户（如需要）

1. 访问 [Billing页面](https://platform.openai.com/account/billing)
2. 添加付款方式
3. 充值账户余额（建议先充值$10-20测试）

---

## ⚙️ 配置API密钥

### 方法1: 使用环境变量（推荐）

#### Windows

```bash
# 临时设置（当前会话有效）
set OPENAI_API_KEY=sk-your-api-key-here

# 永久设置
setx OPENAI_API_KEY "sk-your-api-key-here"
```

#### Linux/Mac

```bash
# 临时设置
export OPENAI_API_KEY="sk-your-api-key-here"

# 永久设置（添加到 ~/.bashrc 或 ~/.zshrc）
echo 'export OPENAI_API_KEY="sk-your-api-key-here"' >> ~/.bashrc
source ~/.bashrc
```

### 方法2: 使用.env文件

1. 复制环境变量模板：

```bash
cp .env.example .env
```

2. 编辑 `.env` 文件：

```bash
# .env
OPENAI_API_KEY=sk-your-api-key-here
OPENAI_ORG_ID=org-your-org-id-here  # 可选
```

3. 确保 `.env` 文件在 `.gitignore` 中（已配置）

### 方法3: 直接修改配置文件

编辑 `config/config.yaml`：

```yaml
models:
  multimodal_llm:
    provider: "openai"
    model_name: "gpt-4-vision-preview"
    api_key: "sk-your-api-key-here"  # 不推荐，有安全风险
    api_base: "https://api.openai.com/v1"
    max_tokens: 1000
    temperature: 0.7
    timeout: 30
```

**⚠️ 注意**: 不推荐直接在配置文件中写API密钥，有泄露风险。

---

## 🧪 测试API连接

### 快速测试

创建测试脚本 `test_openai_api.py`：

```python
import os
import openai
from openai import OpenAI

def test_openai_connection():
    """测试OpenAI API连接"""
    
    # 获取API密钥
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("❌ 未找到OPENAI_API_KEY环境变量")
        return False
    
    print(f"✅ 找到API密钥: {api_key[:10]}...")
    
    try:
        # 创建客户端
        client = OpenAI(api_key=api_key)
        
        # 测试简单的文本生成
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "user", "content": "Hello, this is a test. Please respond with 'API connection successful!'"}
            ],
            max_tokens=50
        )
        
        print("✅ API连接成功!")
        print(f"响应: {response.choices[0].message.content}")
        return True
        
    except Exception as e:
        print(f"❌ API连接失败: {str(e)}")
        return False

if __name__ == "__main__":
    test_openai_connection()
```

运行测试：

```bash
# 安装openai包（如果还没安装）
pip install openai

# 运行测试
python test_openai_api.py
```

### 测试GPT-4V（多模态）

创建 `test_gpt4v.py`：

```python
import os
import base64
from openai import OpenAI

def test_gpt4v():
    """测试GPT-4V多模态功能"""
    
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("❌ 未找到OPENAI_API_KEY环境变量")
        return False
    
    client = OpenAI(api_key=api_key)
    
    try:
        # 创建一个简单的测试图像（1x1像素的红色图片）
        import io
        from PIL import Image
        
        # 创建测试图像
        img = Image.new('RGB', (100, 100), color='red')
        img_buffer = io.BytesIO()
        img.save(img_buffer, format='PNG')
        img_data = img_buffer.getvalue()
        img_base64 = base64.b64encode(img_data).decode('utf-8')
        
        # 测试GPT-4V
        response = client.chat.completions.create(
            model="gpt-4-vision-preview",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "What color is this image?"},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{img_base64}"
                            }
                        }
                    ]
                }
            ],
            max_tokens=50
        )
        
        print("✅ GPT-4V连接成功!")
        print(f"响应: {response.choices[0].message.content}")
        return True
        
    except Exception as e:
        print(f"❌ GPT-4V连接失败: {str(e)}")
        return False

if __name__ == "__main__":
    # 需要安装Pillow
    # pip install Pillow
    test_gpt4v()
```

---

## 🔧 系统集成

### 更新配置

确保系统配置正确，编辑 `config/config.yaml`：

```yaml
models:
  multimodal_llm:
    provider: "openai"
    model_name: "gpt-4-vision-preview"  # 或 "gpt-4o"
    api_key: "${OPENAI_API_KEY}"  # 使用环境变量
    api_base: "https://api.openai.com/v1"
    max_tokens: 1000
    temperature: 0.7
    timeout: 30
    max_images: 10  # 最多处理的图像数量
```

### 验证系统配置

运行系统配置验证：

```bash
# 使用模型配置工具检查
python scripts/change_model.py --show

# 运行LLM服务测试
python -c "
from src.llm_service.service import MultimodalLLMService
import os
if os.getenv('OPENAI_API_KEY'):
    print('✅ API密钥已配置')
    service = MultimodalLLMService()
    print('✅ LLM服务初始化成功')
else:
    print('❌ 请设置OPENAI_API_KEY环境变量')
"
```

---

## 💰 成本估算

### GPT-4V定价（2024年价格）

| 模型 | 输入价格 | 输出价格 | 图像价格 |
|------|---------|---------|---------|
| gpt-4-vision-preview | $0.01/1K tokens | $0.03/1K tokens | $0.00765/image |
| gpt-4o | $0.005/1K tokens | $0.015/1K tokens | $0.00765/image |

### 使用估算

假设每次问答：
- 输入：500 tokens（问题+上下文）
- 输出：200 tokens（答案）
- 图像：5张关键帧

**单次问答成本**：
- GPT-4V: ~$0.045
- GPT-4o: ~$0.043

**100次问答成本**: ~$4.3-4.5

### 成本优化建议

1. **使用GPT-4o**: 比GPT-4V便宜约50%
2. **限制图像数量**: 减少每次传入的图像数量
3. **缓存答案**: 相同问题不重复调用API
4. **使用本地模型**: 对于简单问题使用LLaVA

---

## 🔄 替代方案

### 选项1: 使用本地LLaVA模型

如果不想使用OpenAI API，可以切换到本地模型：

```bash
# 切换到本地LLaVA模型
python scripts/change_model.py --llm llava-7b

# 或使用完全本地配置
python scripts/change_model.py --preset fully-local
```

### 选项2: 使用其他API服务

#### Azure OpenAI

```yaml
models:
  multimodal_llm:
    provider: "azure"
    model_name: "gpt-4-vision"
    api_key: "${AZURE_OPENAI_KEY}"
    api_base: "https://your-resource.openai.azure.com/"
    api_version: "2024-02-15-preview"
```

#### 国内API服务

```yaml
models:
  multimodal_llm:
    provider: "zhipu"  # 智谱AI
    model_name: "glm-4v"
    api_key: "${ZHIPU_API_KEY}"
```

---

## 🛡️ 安全最佳实践

### 1. 保护API密钥

```bash
# ✅ 好的做法
export OPENAI_API_KEY="sk-..."

# ❌ 不好的做法
# 不要在代码中硬编码API密钥
# 不要提交.env文件到Git
# 不要在日志中打印API密钥
```

### 2. 设置使用限制

在OpenAI控制台中：
1. 设置月度使用限制
2. 设置API密钥的使用范围
3. 监控API使用情况

### 3. 轮换API密钥

定期更换API密钥：
1. 生成新的API密钥
2. 更新环境变量
3. 删除旧的API密钥

---

## 🐛 常见问题

### Q1: API密钥无效

**错误**: `Invalid API key`

**解决**:
1. 检查API密钥是否正确复制
2. 确认API密钥没有过期
3. 检查账户是否有余额

### Q2: 配额超限

**错误**: `Rate limit exceeded`

**解决**:
1. 等待一段时间后重试
2. 升级API计划
3. 实现请求限流

### Q3: 模型不可用

**错误**: `Model not found`

**解决**:
1. 检查模型名称是否正确
2. 确认账户有权限使用该模型
3. 尝试使用其他模型

### Q4: 网络连接问题

**错误**: `Connection timeout`

**解决**:
1. 检查网络连接
2. 使用代理（如需要）
3. 增加超时时间

---

## 📝 配置检查清单

完成以下步骤确保API配置正确：

- [ ] 已注册OpenAI账户
- [ ] 已获取API密钥
- [ ] 已设置环境变量 `OPENAI_API_KEY`
- [ ] 已测试API连接
- [ ] 已测试GPT-4V功能
- [ ] 已更新系统配置
- [ ] 已设置使用限制
- [ ] 已准备充足余额

---

## 🚀 快速配置脚本

创建 `setup_openai.py` 快速配置脚本：

```python
#!/usr/bin/env python3
"""
OpenAI API 快速配置脚本
"""

import os
import sys

def setup_openai_api():
    """配置OpenAI API"""
    
    print("🔑 OpenAI API 配置向导")
    print("=" * 40)
    
    # 检查现有配置
    existing_key = os.getenv("OPENAI_API_KEY")
    if existing_key:
        print(f"✅ 已找到现有API密钥: {existing_key[:10]}...")
        choice = input("是否要更新API密钥? (y/N): ").lower()
        if choice != 'y':
            print("保持现有配置")
            return
    
    # 获取API密钥
    print("\n📋 请按以下步骤获取API密钥:")
    print("1. 访问 https://platform.openai.com/api-keys")
    print("2. 登录你的OpenAI账户")
    print("3. 点击 'Create new secret key'")
    print("4. 复制生成的API密钥")
    
    api_key = input("\n🔑 请输入你的OpenAI API密钥: ").strip()
    
    if not api_key.startswith("sk-"):
        print("❌ API密钥格式不正确，应该以 'sk-' 开头")
        return
    
    # 设置环境变量
    os.environ["OPENAI_API_KEY"] = api_key
    
    # 测试连接
    print("\n🧪 测试API连接...")
    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": "Hello"}],
            max_tokens=10
        )
        
        print("✅ API连接测试成功!")
        
        # 保存到.env文件
        with open(".env", "w") as f:
            f.write(f"OPENAI_API_KEY={api_key}\n")
        
        print("✅ API密钥已保存到 .env 文件")
        print("\n🎉 配置完成! 现在可以使用OpenAI API了")
        
        # 提示下一步
        print("\n📖 下一步:")
        print("1. 运行测试: python test_openai_api.py")
        print("2. 配置模型: python scripts/change_model.py --llm gpt4o")
        print("3. 运行系统: docker-compose up -d")
        
    except Exception as e:
        print(f"❌ API连接测试失败: {str(e)}")
        print("请检查API密钥是否正确，账户是否有余额")

if __name__ == "__main__":
    setup_openai_api()
```

运行配置脚本：

```bash
python setup_openai.py
```

---

## 📞 获取帮助

如果遇到问题：

1. **查看OpenAI文档**: https://platform.openai.com/docs
2. **检查API状态**: https://status.openai.com/
3. **查看使用情况**: https://platform.openai.com/usage
4. **联系支持**: https://help.openai.com/

---

**配置完成后，你就可以使用GPT-4V进行多模态视频问答了！** 🎉