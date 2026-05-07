#!/usr/bin/env python3
"""
模型配置更改工具

使用方法:
    python scripts/change_model.py --preset high-performance
    python scripts/change_model.py --clip large --whisper medium
    python scripts/change_model.py --llm local
"""

import argparse
import yaml
from pathlib import Path
from typing import Dict, Any

# 预设配置
PRESETS = {
    "high-performance": {
        "description": "高性能配置 (大模型 + GPU)",
        "models": {
            "clip": {
                "model_name": "openai/clip-vit-large-patch14",
                "device": "cuda",
                "embedding_dim": 768
            },
            "whisper": {
                "model_name": "openai/whisper-large-v3",
                "device": "cuda",
                "language": "zh"
            },
            "sentence_bert": {
                "model_name": "BAAI/bge-large-zh-v1.5",
                "device": "cuda",
                "embedding_dim": 1024
            },
            "llm": {
                "provider": "openai",
                "model_name": "gpt-4o"
            }
        }
    },
    "balanced": {
        "description": "平衡配置 (中等模型)",
        "models": {
            "clip": {
                "model_name": "openai/clip-vit-base-patch16",
                "device": "cuda",
                "embedding_dim": 512
            },
            "whisper": {
                "model_name": "openai/whisper-small",
                "device": "cuda",
                "language": "zh"
            },
            "sentence_bert": {
                "model_name": "sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
                "device": "cuda",
                "embedding_dim": 768
            },
            "llm": {
                "provider": "openai",
                "model_name": "gpt-4-vision-preview"
            }
        }
    },
    "low-resource": {
        "description": "低资源配置 (小模型 + CPU)",
        "models": {
            "clip": {
                "model_name": "openai/clip-vit-base-patch32",
                "device": "cpu",
                "embedding_dim": 512
            },
            "whisper": {
                "model_name": "openai/whisper-tiny",
                "device": "cpu"
            },
            "sentence_bert": {
                "model_name": "sentence-transformers/all-MiniLM-L6-v2",
                "device": "cpu",
                "embedding_dim": 384
            },
            "llm": {
                "provider": "openai",
                "model_name": "gpt-4-vision-preview"
            }
        }
    },
    "fully-local": {
        "description": "完全本地配置 (无API调用)",
        "models": {
            "clip": {
                "model_name": "openai/clip-vit-base-patch32",
                "device": "cuda",
                "embedding_dim": 512
            },
            "whisper": {
                "model_name": "openai/whisper-base",
                "device": "cuda",
                "language": "zh"
            },
            "sentence_bert": {
                "model_name": "sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
                "device": "cuda",
                "embedding_dim": 768
            },
            "llm": {
                "provider": "local",
                "model_name": "liuhaotian/llava-v1.5-7b",
                "device": "cuda",
                "load_in_8bit": True
            }
        }
    },
    "free-cloud": {
        "description": "免费云端配置 (Gemini + 云端特征提取)",
        "models": {
            "clip": {
                "model_name": "openai/clip-vit-base-patch32",
                "device": "cpu",
                "embedding_dim": 512
            },
            "whisper": {
                "model_name": "openai/whisper-base",
                "device": "cpu"
            },
            "sentence_bert": {
                "model_name": "sentence-transformers/all-MiniLM-L6-v2",
                "device": "cpu",
                "embedding_dim": 384
            },
            "llm": {
                "provider": "gemini",
                "model_name": "gemini-pro-vision"
            }
        }
    },
    "free-local": {
        "description": "免费本地配置 (Ollama + 本地特征提取)",
        "models": {
            "clip": {
                "model_name": "openai/clip-vit-base-patch32",
                "device": "cpu",
                "embedding_dim": 512
            },
            "whisper": {
                "model_name": "openai/whisper-base",
                "device": "cpu"
            },
            "sentence_bert": {
                "model_name": "sentence-transformers/all-MiniLM-L6-v2",
                "device": "cpu",
                "embedding_dim": 384
            },
            "llm": {
                "provider": "ollama",
                "model_name": "llava"
            }
        }
    }
}

# 单个模型选项
MODEL_OPTIONS = {
    "clip": {
        "tiny": "openai/clip-vit-base-patch32",
        "base": "openai/clip-vit-base-patch16",
        "large": "openai/clip-vit-large-patch14"
    },
    "whisper": {
        "tiny": "openai/whisper-tiny",
        "base": "openai/whisper-base",
        "small": "openai/whisper-small",
        "medium": "openai/whisper-medium",
        "large": "openai/whisper-large-v3"
    },
    "sentence_bert": {
        "mini": "sentence-transformers/all-MiniLM-L6-v2",
        "base": "sentence-transformers/all-mpnet-base-v2",
        "multilingual": "sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
        "chinese": "BAAI/bge-large-zh-v1.5"
    },
    "llm": {
        "gemini": {"provider": "gemini", "model_name": "gemini-pro-vision"},
        "gemini-pro": {"provider": "gemini", "model_name": "gemini-pro"},
        "hf-blip": {"provider": "huggingface", "model_name": "Salesforce/blip-image-captioning-base"},
        "hf-blip2": {"provider": "huggingface", "model_name": "Salesforce/blip2-opt-2.7b"},
        "ollama-llava": {"provider": "ollama", "model_name": "llava"},
        "ollama-llava13b": {"provider": "ollama", "model_name": "llava:13b"},
        "gpt4v": {"provider": "openai", "model_name": "gpt-4-vision-preview"},
        "gpt4o": {"provider": "openai", "model_name": "gpt-4o"},
        "llava-7b": {"provider": "local", "model_name": "liuhaotian/llava-v1.5-7b"},
        "llava-13b": {"provider": "local", "model_name": "liuhaotian/llava-v1.5-13b"}
    }
}


def load_config(config_path: Path) -> Dict[str, Any]:
    """加载配置文件"""
    if config_path.exists():
        with open(config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    return {}


def save_config(config: Dict[str, Any], config_path: Path):
    """保存配置文件"""
    config_path.parent.mkdir(parents=True, exist_ok=True)
    with open(config_path, 'w', encoding='utf-8') as f:
        yaml.dump(config, f, default_flow_style=False, allow_unicode=True)


def apply_preset(preset_name: str, config_path: Path):
    """应用预设配置"""
    if preset_name not in PRESETS:
        print(f"❌ 未知的预设: {preset_name}")
        print(f"可用预设: {', '.join(PRESETS.keys())}")
        return False
    
    preset = PRESETS[preset_name]
    print(f"📦 应用预设: {preset_name}")
    print(f"   {preset['description']}")
    
    config = load_config(config_path)
    config['models'] = preset['models']
    save_config(config, config_path)
    
    print(f"✅ 配置已更新: {config_path}")
    return True


def update_model(model_type: str, model_size: str, config_path: Path):
    """更新单个模型配置"""
    if model_type not in MODEL_OPTIONS:
        print(f"❌ 未知的模型类型: {model_type}")
        return False
    
    if model_size not in MODEL_OPTIONS[model_type]:
        print(f"❌ 未知的模型大小: {model_size}")
        print(f"可用选项: {', '.join(MODEL_OPTIONS[model_type].keys())}")
        return False
    
    config = load_config(config_path)
    if 'models' not in config:
        config['models'] = {}
    
    model_config = MODEL_OPTIONS[model_type][model_size]
    
    if model_type == "llm":
        config['models'][model_type] = model_config
    else:
        if model_type not in config['models']:
            config['models'][model_type] = {}
        
        if isinstance(model_config, str):
            config['models'][model_type]['model_name'] = model_config
        else:
            config['models'][model_type].update(model_config)
    
    save_config(config, config_path)
    print(f"✅ 已更新 {model_type} 模型为 {model_size}")
    return True


def show_current_config(config_path: Path):
    """显示当前配置"""
    config = load_config(config_path)
    
    if 'models' not in config:
        print("⚠️  未找到模型配置")
        return
    
    print("\n📋 当前模型配置:")
    print("=" * 60)
    
    models = config['models']
    
    if 'clip' in models:
        print(f"\n🖼️  CLIP (视觉特征):")
        print(f"   模型: {models['clip'].get('model_name', 'N/A')}")
        print(f"   设备: {models['clip'].get('device', 'N/A')}")
        print(f"   维度: {models['clip'].get('embedding_dim', 'N/A')}")
    
    if 'whisper' in models:
        print(f"\n🎵 Whisper (音频特征):")
        print(f"   模型: {models['whisper'].get('model_name', 'N/A')}")
        print(f"   设备: {models['whisper'].get('device', 'N/A')}")
        print(f"   语言: {models['whisper'].get('language', 'auto')}")
    
    if 'sentence_bert' in models:
        print(f"\n📝 Sentence-BERT (文本特征):")
        print(f"   模型: {models['sentence_bert'].get('model_name', 'N/A')}")
        print(f"   设备: {models['sentence_bert'].get('device', 'N/A')}")
        print(f"   维度: {models['sentence_bert'].get('embedding_dim', 'N/A')}")
    
    if 'llm' in models:
        print(f"\n🤖 多模态大模型:")
        print(f"   提供商: {models['llm'].get('provider', 'N/A')}")
        print(f"   模型: {models['llm'].get('model_name', 'N/A')}")
        if models['llm'].get('provider') == 'local':
            print(f"   设备: {models['llm'].get('device', 'N/A')}")
            print(f"   8位量化: {models['llm'].get('load_in_8bit', False)}")
    
    print("\n" + "=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="多模态视频问答系统 - 模型配置工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 应用预设配置
  python scripts/change_model.py --preset high-performance
  python scripts/change_model.py --preset balanced
  
  # 更改单个模型
  python scripts/change_model.py --clip large
  python scripts/change_model.py --whisper medium --sentence-bert chinese
  python scripts/change_model.py --llm llava-7b
  
  # 查看当前配置
  python scripts/change_model.py --show
        """
    )
    
    parser.add_argument(
        '--config',
        type=Path,
        default=Path('config/config.yaml'),
        help='配置文件路径 (默认: config/config.yaml)'
    )
    
    parser.add_argument(
        '--preset',
        choices=list(PRESETS.keys()),
        help='应用预设配置'
    )
    
    parser.add_argument(
        '--clip',
        choices=list(MODEL_OPTIONS['clip'].keys()),
        help='CLIP模型大小'
    )
    
    parser.add_argument(
        '--whisper',
        choices=list(MODEL_OPTIONS['whisper'].keys()),
        help='Whisper模型大小'
    )
    
    parser.add_argument(
        '--sentence-bert',
        choices=list(MODEL_OPTIONS['sentence_bert'].keys()),
        help='Sentence-BERT模型类型'
    )
    
    parser.add_argument(
        '--llm',
        choices=list(MODEL_OPTIONS['llm'].keys()),
        help='多模态大模型'
    )
    
    parser.add_argument(
        '--show',
        action='store_true',
        help='显示当前配置'
    )
    
    parser.add_argument(
        '--device',
        choices=['cuda', 'cpu'],
        help='设置所有模型的设备'
    )
    
    args = parser.parse_args()
    
    # 显示当前配置
    if args.show:
        show_current_config(args.config)
        return
    
    # 应用预设
    if args.preset:
        if apply_preset(args.preset, args.config):
            show_current_config(args.config)
        return
    
    # 更新单个模型
    updated = False
    
    if args.clip:
        updated |= update_model('clip', args.clip, args.config)
    
    if args.whisper:
        updated |= update_model('whisper', args.whisper, args.config)
    
    if getattr(args, 'sentence_bert'):
        updated |= update_model('sentence_bert', args.sentence_bert, args.config)
    
    if args.llm:
        updated |= update_model('llm', args.llm, args.config)
    
    # 更新设备
    if args.device:
        config = load_config(args.config)
        if 'models' in config:
            for model_type in ['clip', 'whisper', 'sentence_bert']:
                if model_type in config['models']:
                    config['models'][model_type]['device'] = args.device
            if 'llm' in config['models'] and config['models']['llm'].get('provider') == 'local':
                config['models']['llm']['device'] = args.device
            save_config(config, args.config)
            print(f"✅ 已将所有模型设备设置为 {args.device}")
            updated = True
    
    if updated:
        print("\n" + "=" * 60)
        print("⚠️  重要提示:")
        print("   1. 重启服务以应用更改")
        print("   2. 如果更改了特征提取模型，需要重新处理视频")
        print("   3. 运行: python scripts/reprocess_videos.py --all")
        print("=" * 60)
        show_current_config(args.config)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
