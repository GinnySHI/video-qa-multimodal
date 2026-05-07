#!/usr/bin/env python3
"""
快速免费API设置脚本

一键配置Google Gemini免费API，让系统立即可用
"""

import os
import sys
from pathlib import Path


def main():
    print("🚀 快速免费API设置")
    print("=" * 30)
    print("让你的多模态视频问答系统立即可用!")
    print()
    
    # 检查是否已有配置
    env_file = Path(".env")
    if env_file.exists():
        with open(env_file, "r", encoding="utf-8") as f:
            content = f.read()
            if "GEMINI_API_KEY=" in content and "your_gemini_api_key_here" not in content:
                print("✅ 检测到已有Gemini API配置")
                test_choice = input("是否测试现有配置? (y/n): ").lower().strip()
                if test_choice in ['y', 'yes', '是']:
                    os.system("python test_free_apis.py")
                    return
    
    print("🎯 推荐方案: Google Gemini Pro Vision")
    print("✅ 完全免费 (每分钟60次请求)")
    print("✅ 支持多模态 (文本+图像)")
    print("✅ 效果接近GPT-4V")
    print("✅ 官方API，稳定可靠")
    print()
    
    print("📋 获取免费API密钥:")
    print("1. 访问: https://makersuite.google.com/app/apikey")
    print("2. 使用Google账户登录")
    print("3. 点击 'Create API Key'")
    print("4. 复制生成的API密钥")
    print()
    
    # 获取API密钥
    api_key = input("🔑 请粘贴你的Gemini API密钥: ").strip()
    
    if not api_key:
        print("❌ API密钥不能为空")
        return
    
    if api_key == "your_gemini_api_key_here":
        print("❌ 请输入真实的API密钥")
        return
    
    # 保存到.env文件
    try:
        env_content = f"""# Google Gemini API配置 (免费)
GEMINI_API_KEY={api_key}

# LLM服务配置
LLM_SERVICE_TYPE=gemini
LLM_API_KEY={api_key}
LLM_MODEL_NAME=gemini-pro-vision
LLM_MAX_TOKENS=1000
LLM_TIMEOUT=30.0
"""
        
        with open(".env", "w", encoding="utf-8") as f:
            f.write(env_content)
        
        print("✅ API密钥已保存到 .env 文件")
        
        # 测试连接
        print("\n🧪 测试API连接...")
        try:
            import google.generativeai as genai
            genai.configure(api_key=api_key)
            model = genai.GenerativeModel('gemini-pro')
            response = model.generate_content("Hello")
            print("✅ Gemini API连接成功!")
            print(f"测试响应: {response.text[:50]}...")
        except ImportError:
            print("⚠️  需要安装依赖: pip install google-generativeai")
            install = input("是否现在安装? (y/n): ").lower().strip()
            if install in ['y', 'yes', '是']:
                os.system("pip install google-generativeai")
                print("✅ 依赖安装完成")
        except Exception as e:
            print(f"❌ API测试失败: {str(e)}")
            return
        
        # 配置系统
        print("\n⚙️  配置系统使用Gemini...")
        os.system("python scripts/change_model.py --preset free-cloud")
        
        print("\n🎉 设置完成!")
        print("\n📖 下一步:")
        print("1. 运行完整测试: python test_free_apis.py")
        print("2. 验证系统: python scripts/quick_task16_verification.py")
        print("3. 查看配置: python scripts/change_model.py --show")
        
    except Exception as e:
        print(f"❌ 配置保存失败: {str(e)}")


if __name__ == "__main__":
    main()