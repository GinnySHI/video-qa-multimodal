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
            return test_existing_api(existing_key)
    
    # 获取API密钥
    print("\n📋 请按以下步骤获取API密钥:")
    print("1. 访问 https://platform.openai.com/api-keys")
    print("2. 登录你的OpenAI账户")
    print("3. 点击 'Create new secret key'")
    print("4. 复制生成的API密钥")
    
    api_key = input("\n🔑 请输入你的OpenAI API密钥: ").strip()
    
    if not api_key:
        print("❌ API密钥不能为空")
        return False
    
    if not api_key.startswith("sk-"):
        print("❌ API密钥格式不正确，应该以 'sk-' 开头")
        return False
    
    # 设置环境变量
    os.environ["OPENAI_API_KEY"] = api_key
    
    # 测试连接
    if test_api_connection(api_key):
        # 保存到.env文件
        save_to_env_file(api_key)
        print_next_steps()
        return True
    else:
        return False

def test_existing_api(api_key):
    """测试现有API密钥"""
    print("\n🧪 测试现有API连接...")
    return test_api_connection(api_key)

def test_api_connection(api_key):
    """测试API连接"""
    try:
        # 检查是否安装了openai包
        try:
            from openai import OpenAI
        except ImportError:
            print("❌ 未安装openai包，正在安装...")
            import subprocess
            subprocess.check_call([sys.executable, "-m", "pip", "install", "openai"])
            from openai import OpenAI
        
        client = OpenAI(api_key=api_key)
        
        print("   正在测试基础连接...")
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": "Hello, this is a test."}],
            max_tokens=10
        )
        
        print("✅ API连接测试成功!")
        print(f"   响应: {response.choices[0].message.content}")
        
        # 测试GPT-4V（如果可用）
        try:
            print("   正在测试GPT-4V...")
            response = client.chat.completions.create(
                model="gpt-4-vision-preview",
                messages=[
                    {
                        "role": "user", 
                        "content": [
                            {"type": "text", "text": "Say 'GPT-4V test successful'"}
                        ]
                    }
                ],
                max_tokens=10
            )
            print("✅ GPT-4V测试成功!")
            print(f"   响应: {response.choices[0].message.content}")
        except Exception as e:
            print(f"⚠️  GPT-4V测试失败: {str(e)}")
            print("   可能需要升级账户或等待访问权限")
        
        return True
        
    except Exception as e:
        print(f"❌ API连接测试失败: {str(e)}")
        
        # 提供常见错误的解决建议
        error_str = str(e).lower()
        if "invalid api key" in error_str:
            print("💡 建议: 请检查API密钥是否正确复制")
        elif "insufficient_quota" in error_str:
            print("💡 建议: 请检查账户余额，可能需要充值")
        elif "rate_limit" in error_str:
            print("💡 建议: 请等待几分钟后重试")
        elif "timeout" in error_str:
            print("💡 建议: 请检查网络连接")
        
        return False

def save_to_env_file(api_key):
    """保存API密钥到.env文件"""
    try:
        # 读取现有.env文件内容
        env_content = ""
        if os.path.exists(".env"):
            with open(".env", "r") as f:
                lines = f.readlines()
            
            # 过滤掉现有的OPENAI_API_KEY行
            lines = [line for line in lines if not line.startswith("OPENAI_API_KEY=")]
            env_content = "".join(lines)
        
        # 添加新的API密钥
        with open(".env", "w") as f:
            f.write(env_content)
            if env_content and not env_content.endswith("\n"):
                f.write("\n")
            f.write(f"OPENAI_API_KEY={api_key}\n")
        
        print("✅ API密钥已保存到 .env 文件")
        
    except Exception as e:
        print(f"⚠️  保存.env文件失败: {str(e)}")
        print("   你可以手动创建.env文件并添加:")
        print(f"   OPENAI_API_KEY={api_key}")

def print_next_steps():
    """打印下一步操作"""
    print("\n🎉 配置完成! 现在可以使用OpenAI API了")
    print("\n📖 下一步操作:")
    print("1. 测试API: python test_openai_api.py")
    print("2. 配置模型: python scripts/change_model.py --llm gpt4o")
    print("3. 运行验证: python scripts/quick_task16_verification.py")
    print("4. 启动系统: docker-compose up -d")
    
    print("\n💰 成本提醒:")
    print("- GPT-4V: ~$0.045/次问答")
    print("- GPT-4o: ~$0.043/次问答")
    print("- 建议先充值$10-20进行测试")
    
    print("\n🔧 可选配置:")
    print("- 使用本地模型: python scripts/change_model.py --preset fully-local")
    print("- 查看配置: python scripts/change_model.py --show")

def create_test_script():
    """创建API测试脚本"""
    test_script = '''#!/usr/bin/env python3
"""
OpenAI API 连接测试脚本
"""

import os
from openai import OpenAI

def test_openai_connection():
    """测试OpenAI API连接"""
    
    # 获取API密钥
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("❌ 未找到OPENAI_API_KEY环境变量")
        print("请运行: python setup_openai.py")
        return False
    
    print(f"✅ 找到API密钥: {api_key[:10]}...")
    
    try:
        # 创建客户端
        client = OpenAI(api_key=api_key)
        
        # 测试基础文本生成
        print("🧪 测试基础文本生成...")
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "user", "content": "Hello, this is a test. Please respond with 'API connection successful!'"}
            ],
            max_tokens=50
        )
        
        print("✅ 基础API连接成功!")
        print(f"响应: {response.choices[0].message.content}")
        
        # 测试GPT-4V
        print("\\n🧪 测试GPT-4V多模态功能...")
        try:
            response = client.chat.completions.create(
                model="gpt-4-vision-preview",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Please respond with 'GPT-4V connection successful!'"}
                        ]
                    }
                ],
                max_tokens=50
            )
            
            print("✅ GPT-4V连接成功!")
            print(f"响应: {response.choices[0].message.content}")
            
        except Exception as e:
            print(f"⚠️  GPT-4V测试失败: {str(e)}")
            print("可能需要升级账户或申请访问权限")
        
        return True
        
    except Exception as e:
        print(f"❌ API连接失败: {str(e)}")
        return False

if __name__ == "__main__":
    test_openai_connection()
'''
    
    with open("test_openai_api.py", "w", encoding="utf-8") as f:
        f.write(test_script)
    
    print("✅ 已创建测试脚本: test_openai_api.py")

def main():
    """主函数"""
    print("🚀 多模态视频问答系统 - OpenAI API 配置")
    print("=" * 50)
    
    # 创建测试脚本
    create_test_script()
    
    # 配置API
    success = setup_openai_api()
    
    if success:
        print("\n" + "=" * 50)
        print("🎊 恭喜! OpenAI API配置成功!")
        print("现在可以使用GPT-4V进行多模态视频问答了!")
    else:
        print("\n" + "=" * 50)
        print("❌ 配置失败，请检查API密钥和网络连接")
        print("如需帮助，请查看: OPENAI_API_SETUP_GUIDE.md")

if __name__ == "__main__":
    main()