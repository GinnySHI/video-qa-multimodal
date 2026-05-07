#!/usr/bin/env python3
"""
免费API配置向导

帮助用户配置Google Gemini、Hugging Face或Ollama等免费API服务
"""

import os
import sys
from pathlib import Path


def setup_gemini():
    """配置Google Gemini API"""
    print("🔑 Google Gemini API 配置")
    print("=" * 30)
    
    print("📋 获取API密钥步骤:")
    print("1. 访问 https://makersuite.google.com/app/apikey")
    print("2. 登录Google账户")
    print("3. 点击 'Create API Key'")
    print("4. 复制API密钥")
    
    api_key = input("\n🔑 请输入Gemini API密钥: ").strip()
    
    if not api_key:
        print("❌ API密钥不能为空")
        return False
    
    # 设置环境变量
    os.environ["GEMINI_API_KEY"] = api_key
    
    # 测试连接
    try:
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel('gemini-pro')
        
        response = model.generate_content("Hello, this is a test.")
        print("✅ Gemini API连接成功!")
        print(f"响应: {response.text}")
        
        # 保存到.env文件
        env_path = Path(".env")
        env_content = ""
        
        if env_path.exists():
            with open(env_path, "r", encoding="utf-8") as f:
                env_content = f.read()
        
        # 检查是否已存在GEMINI_API_KEY
        if "GEMINI_API_KEY=" not in env_content:
            with open(env_path, "a", encoding="utf-8") as f:
                f.write(f"\n# Google Gemini API配置\nGEMINI_API_KEY={api_key}\n")
        else:
            # 替换现有的密钥
            lines = env_content.split('\n')
            new_lines = []
            for line in lines:
                if line.startswith("GEMINI_API_KEY="):
                    new_lines.append(f"GEMINI_API_KEY={api_key}")
                else:
                    new_lines.append(line)
            
            with open(env_path, "w", encoding="utf-8") as f:
                f.write('\n'.join(new_lines))
        
        print("✅ API密钥已保存到 .env 文件")
        return True
        
    except ImportError:
        print("❌ 请先安装: pip install google-generativeai")
        return False
    except Exception as e:
        print(f"❌ API连接失败: {str(e)}")
        return False


def setup_huggingface():
    """配置Hugging Face"""
    print("\n🤗 Hugging Face 配置")
    print("=" * 30)
    
    print("📋 获取Token步骤:")
    print("1. 访问 https://huggingface.co/settings/tokens")
    print("2. 注册/登录账户")
    print("3. 点击 'New token'")
    print("4. 复制Access Token")
    
    token = input("\n🔑 请输入HF Token (可选，按Enter跳过): ").strip()
    
    if token:
        os.environ["HF_TOKEN"] = token
        
        # 保存到.env文件
        env_path = Path(".env")
        env_content = ""
        
        if env_path.exists():
            with open(env_path, "r", encoding="utf-8") as f:
                env_content = f.read()
        
        if "HF_TOKEN=" not in env_content:
            with open(env_path, "a", encoding="utf-8") as f:
                f.write(f"\n# Hugging Face Token\nHF_TOKEN={token}\n")
        
        print("✅ HF Token已保存")
    
    # 测试本地模型
    try:
        from transformers import pipeline
        print("✅ Transformers库可用，可以使用本地模型")
        
        # 测试简单的pipeline
        print("🧪 测试图像描述模型...")
        pipe = pipeline("image-to-text", model="Salesforce/blip-image-captioning-base")
        print("✅ 图像描述模型加载成功")
        
        return True
    except ImportError:
        print("❌ 请先安装: pip install transformers torch")
        return False
    except Exception as e:
        print(f"⚠️  模型加载警告: {str(e)}")
        print("💡 这可能是正常的，模型会在首次使用时下载")
        return True


def setup_ollama():
    """配置Ollama本地服务"""
    print("\n🦙 Ollama 本地配置")
    print("=" * 30)
    
    print("📋 安装Ollama步骤:")
    print("1. 访问 https://ollama.ai/download")
    print("2. 下载并安装Ollama")
    print("3. 运行: ollama pull llava")
    print("4. 启动服务: ollama serve")
    
    # 检查Ollama是否可用
    try:
        import requests
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        if response.status_code == 200:
            print("✅ Ollama服务运行中")
            
            # 检查可用模型
            models = response.json().get('models', [])
            llava_models = [m for m in models if 'llava' in m.get('name', '').lower()]
            
            if llava_models:
                print(f"✅ 找到LLaVA模型: {[m['name'] for m in llava_models]}")
            else:
                print("⚠️  未找到LLaVA模型，请运行: ollama pull llava")
            
            return True
        else:
            print("❌ Ollama服务未响应")
            return False
            
    except ImportError:
        print("❌ 请先安装: pip install requests")
        return False
    except Exception as e:
        print(f"❌ 无法连接到Ollama服务: {str(e)}")
        print("💡 请确保Ollama已安装并运行: ollama serve")
        return False


def install_dependencies():
    """安装必要的依赖"""
    print("\n📦 安装依赖包")
    print("=" * 30)
    
    dependencies = {
        "google-generativeai": "Google Gemini API",
        "transformers": "Hugging Face模型",
        "torch": "PyTorch (Transformers依赖)",
        "ollama": "Ollama Python客户端",
        "requests": "HTTP请求库"
    }
    
    for package, description in dependencies.items():
        try:
            __import__(package.replace('-', '_'))
            print(f"✅ {package} - {description}")
        except ImportError:
            print(f"❌ {package} - {description} (未安装)")
            
            install = input(f"是否安装 {package}? (y/n): ").lower().strip()
            if install in ['y', 'yes', '是']:
                os.system(f"pip install {package}")


def update_config():
    """更新系统配置以使用免费API"""
    print("\n⚙️  更新系统配置")
    print("=" * 30)
    
    # 检查配置文件
    config_path = Path("config/config.yaml")
    if not config_path.exists():
        print("❌ 未找到配置文件: config/config.yaml")
        return False
    
    print("🔧 可用的免费配置预设:")
    print("1. free-cloud - 使用Google Gemini (推荐)")
    print("2. free-local - 使用Ollama本地模型")
    print("3. 手动配置")
    
    choice = input("请选择配置方案 (1/2/3): ").strip()
    
    if choice == "1":
        print("🚀 配置Google Gemini...")
        os.system("python scripts/change_model.py --preset free-cloud")
        print("✅ 已配置为使用Google Gemini")
    elif choice == "2":
        print("🚀 配置Ollama本地模型...")
        os.system("python scripts/change_model.py --preset free-local")
        print("✅ 已配置为使用Ollama")
    elif choice == "3":
        print("🔧 手动配置选项:")
        print("- python scripts/change_model.py --llm gemini")
        print("- python scripts/change_model.py --llm ollama-llava")
        print("- python scripts/change_model.py --llm hf-blip")
    
    return True


def main():
    print("🆓 免费API配置向导")
    print("=" * 40)
    print("帮助你配置完全免费的多模态AI服务")
    print()
    
    # 检查Python版本
    if sys.version_info < (3, 8):
        print("❌ 需要Python 3.8或更高版本")
        return
    
    print("🎯 推荐方案:")
    print("1. Google Gemini Pro Vision (免费，效果好)")
    print("2. Hugging Face模型 (免费，多选择)")
    print("3. Ollama本地模型 (完全本地，无限制)")
    print("4. 全部配置")
    print("5. 只安装依赖")
    
    choice = input("\n请选择配置方案 (1-5): ").strip()
    
    success_count = 0
    
    if choice == "5":
        install_dependencies()
        return
    
    if choice in ['1', '4']:
        print("\n" + "="*50)
        if setup_gemini():
            success_count += 1
            print("🎉 Gemini配置成功!")
        else:
            print("❌ Gemini配置失败")
    
    if choice in ['2', '4']:
        print("\n" + "="*50)
        if setup_huggingface():
            success_count += 1
            print("🎉 Hugging Face配置成功!")
        else:
            print("❌ Hugging Face配置失败")
    
    if choice in ['3', '4']:
        print("\n" + "="*50)
        if setup_ollama():
            success_count += 1
            print("🎉 Ollama配置成功!")
        else:
            print("❌ Ollama配置失败")
    
    # 更新系统配置
    if success_count > 0:
        print("\n" + "="*50)
        update_config()
    
    print("\n🎯 下一步:")
    print("1. 测试API连接: python test_free_apis.py")
    print("2. 查看当前配置: python scripts/change_model.py --show")
    print("3. 运行系统验证: python scripts/quick_task16_verification.py")
    
    if success_count > 0:
        print(f"\n🎉 成功配置了 {success_count} 个免费API服务!")
    else:
        print("\n⚠️  没有成功配置任何服务，请检查错误信息")


if __name__ == "__main__":
    main()