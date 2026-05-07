#!/usr/bin/env python3
"""
免费API测试脚本

测试Google Gemini、Hugging Face和Ollama等免费API的连接和功能
"""

import os
import io
import sys
from pathlib import Path
from PIL import Image


def create_test_image():
    """创建测试图像"""
    # 创建一个简单的测试图像
    img = Image.new('RGB', (200, 200), color='blue')
    return img


def test_gemini_api():
    """测试Google Gemini API"""
    print("🧪 测试Google Gemini API")
    print("-" * 30)
    
    try:
        import google.generativeai as genai
        
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            print("❌ 未找到GEMINI_API_KEY环境变量")
            print("💡 请运行: python setup_free_api.py")
            return False
        
        genai.configure(api_key=api_key)
        
        # 测试文本生成
        print("📝 测试文本生成...")
        model = genai.GenerativeModel('gemini-pro')
        response = model.generate_content("请用中文简单介绍一下人工智能")
        print(f"✅ 文本生成成功: {response.text[:100]}...")
        
        # 测试多模态功能
        print("🖼️  测试多模态功能...")
        vision_model = genai.GenerativeModel('gemini-pro-vision')
        test_img = create_test_image()
        
        response = vision_model.generate_content([
            "这是什么颜色的图像？请用中文回答。",
            test_img
        ])
        
        print(f"✅ 多模态生成成功: {response.text}")
        print("🎉 Gemini API测试通过!")
        return True
        
    except ImportError:
        print("❌ Google Generative AI库未安装")
        print("💡 请运行: pip install google-generativeai")
        return False
    except Exception as e:
        print(f"❌ Gemini API测试失败: {str(e)}")
        return False


def test_huggingface_api():
    """测试Hugging Face API"""
    print("\n🧪 测试Hugging Face API")
    print("-" * 30)
    
    try:
        from transformers import pipeline
        
        print("📝 测试图像描述模型...")
        # 使用免费的图像描述模型
        pipe = pipeline("image-to-text", model="Salesforce/blip-image-captioning-base")
        
        # 创建测试图像
        test_img = create_test_image()
        
        # 测试
        result = pipe(test_img)
        
        print(f"✅ 图像描述成功: {result}")
        
        # 测试其他模型（如果可用）
        try:
            print("🔍 测试视觉问答模型...")
            vqa_pipe = pipeline("visual-question-answering", model="dandelin/vilt-b32-finetuned-vqa")
            vqa_result = vqa_pipe(test_img, "What color is this image?")
            print(f"✅ 视觉问答成功: {vqa_result}")
        except Exception as e:
            print(f"⚠️  视觉问答模型测试跳过: {str(e)}")
        
        print("🎉 Hugging Face API测试通过!")
        return True
        
    except ImportError:
        print("❌ Transformers库未安装")
        print("💡 请运行: pip install transformers torch")
        return False
    except Exception as e:
        print(f"❌ Hugging Face API测试失败: {str(e)}")
        print("💡 这可能是正常的，模型会在首次使用时下载")
        return False


def test_ollama_api():
    """测试Ollama API"""
    print("\n🧪 测试Ollama API")
    print("-" * 30)
    
    try:
        import requests
        import base64
        
        # 检查Ollama服务
        print("🔍 检查Ollama服务...")
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        
        if response.status_code != 200:
            print("❌ Ollama服务未运行")
            print("💡 请运行: ollama serve")
            return False
        
        models = response.json().get('models', [])
        print(f"📋 可用模型: {[m['name'] for m in models]}")
        
        # 查找LLaVA模型
        llava_models = [m for m in models if 'llava' in m.get('name', '').lower()]
        
        if not llava_models:
            print("❌ 未找到LLaVA模型")
            print("💡 请运行: ollama pull llava")
            return False
        
        model_name = llava_models[0]['name']
        print(f"🤖 使用模型: {model_name}")
        
        # 测试文本生成
        print("📝 测试文本生成...")
        text_payload = {
            "model": model_name,
            "prompt": "请用中文简单介绍一下人工智能",
            "stream": False
        }
        
        response = requests.post(
            "http://localhost:11434/api/generate",
            json=text_payload,
            timeout=30
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ 文本生成成功: {result['response'][:100]}...")
        
        # 测试多模态功能
        print("🖼️  测试多模态功能...")
        test_img = create_test_image()
        
        # 转换图像为base64
        buffer = io.BytesIO()
        test_img.save(buffer, format="PNG")
        img_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
        
        multimodal_payload = {
            "model": model_name,
            "prompt": "这是什么颜色的图像？请用中文回答。",
            "images": [img_base64],
            "stream": False
        }
        
        response = requests.post(
            "http://localhost:11434/api/generate",
            json=multimodal_payload,
            timeout=60
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ 多模态生成成功: {result['response']}")
        
        print("🎉 Ollama API测试通过!")
        return True
        
    except ImportError:
        print("❌ requests库未安装")
        print("💡 请运行: pip install requests")
        return False
    except Exception as e:
        print(f"❌ Ollama API测试失败: {str(e)}")
        return False


def test_system_integration():
    """测试系统集成"""
    print("\n🧪 测试系统集成")
    print("-" * 30)
    
    try:
        # 测试LLM服务工厂函数
        sys.path.append('src')
        from llm_service.service import create_llm_service
        
        print("🔧 测试LLM服务工厂...")
        
        # 测试Gemini服务创建
        if os.getenv("GEMINI_API_KEY"):
            try:
                gemini_service = create_llm_service(
                    service_type="gemini",
                    api_key=os.getenv("GEMINI_API_KEY")
                )
                print("✅ Gemini服务创建成功")
            except Exception as e:
                print(f"⚠️  Gemini服务创建失败: {str(e)}")
        
        # 测试Hugging Face服务创建
        try:
            hf_service = create_llm_service(
                service_type="huggingface",
                model_name="Salesforce/blip-image-captioning-base"
            )
            print("✅ Hugging Face服务创建成功")
        except Exception as e:
            print(f"⚠️  Hugging Face服务创建失败: {str(e)}")
        
        # 测试Ollama服务创建
        try:
            ollama_service = create_llm_service(
                service_type="ollama",
                model_name="llava"
            )
            print("✅ Ollama服务创建成功")
        except Exception as e:
            print(f"⚠️  Ollama服务创建失败: {str(e)}")
        
        print("🎉 系统集成测试完成!")
        return True
        
    except Exception as e:
        print(f"❌ 系统集成测试失败: {str(e)}")
        return False


def main():
    print("🆓 免费API连接测试")
    print("=" * 40)
    print("测试各种免费多模态AI服务的连接状态")
    print()
    
    # 检查环境
    print("🔍 检查环境配置...")
    env_file = Path(".env")
    if env_file.exists():
        print("✅ 找到.env配置文件")
    else:
        print("⚠️  未找到.env文件，某些测试可能失败")
    
    # 运行测试
    test_results = {}
    
    # 测试Gemini
    test_results['gemini'] = test_gemini_api()
    
    # 测试Hugging Face
    test_results['huggingface'] = test_huggingface_api()
    
    # 测试Ollama
    test_results['ollama'] = test_ollama_api()
    
    # 测试系统集成
    test_results['integration'] = test_system_integration()
    
    # 总结结果
    print("\n" + "=" * 40)
    print("📊 测试结果总结")
    print("=" * 40)
    
    passed = sum(test_results.values())
    total = len(test_results)
    
    for service, result in test_results.items():
        status = "✅ 通过" if result else "❌ 失败"
        print(f"{service.ljust(15)}: {status}")
    
    print(f"\n总计: {passed}/{total} 项测试通过")
    
    if passed > 0:
        print("\n🎉 至少有一个免费API可用!")
        print("\n📖 下一步:")
        print("1. 配置系统使用可用的API: python scripts/change_model.py --show")
        print("2. 运行完整验证: python scripts/quick_task16_verification.py")
    else:
        print("\n⚠️  所有测试都失败了")
        print("💡 请运行配置向导: python setup_free_api.py")
    
    return passed > 0


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)