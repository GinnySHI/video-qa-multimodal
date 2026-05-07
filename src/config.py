"""
配置管理模块
"""

import os
from pathlib import Path
from typing import Any, Dict, List

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings


class AppConfig(BaseSettings):
    """应用配置"""
    name: str = "multimodal-video-qa-system"
    version: str = "1.0.0"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8000


class VideoConfig(BaseSettings):
    """视频处理配置"""
    max_file_size_gb: int = 2
    supported_formats: List[str] = ["mp4", "avi", "mov", "mkv"]
    frame_extraction_fps: int = 1
    max_frames_per_video: int = 1000
    temp_dir: str = "./data/temp"
    storage_dir: str = "./data/videos"


class ModelConfig(BaseSettings):
    """模型配置"""
    clip_model_name: str = "openai/clip-vit-base-patch32"
    clip_embedding_dim: int = 512
    whisper_model_name: str = "openai/whisper-base"
    whisper_embedding_dim: int = 512
    sentence_bert_model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    sentence_bert_embedding_dim: int = 768
    device: str = "cuda"


class LLMConfig(BaseSettings):
    """多模态大模型配置"""
    model_config = {"env_prefix": "LLM_"}
    
    service_type: str = "gemini"  # "gpt4v", "llava", "gemini", "huggingface", "ollama"
    api_key: str = Field(default="")  # API key (for GPT-4V, Gemini)
    model_name: str = Field(default="gemini-pro-vision")  # Model name
    max_images: int = 10  # Maximum number of images
    timeout: float = 30.0  # Timeout in seconds
    max_tokens: int = 1000  # Maximum tokens to generate
    temperature: float = 0.7  # Generation temperature
    
    # Provider-specific settings
    gemini_api_key: str = Field(default="", env="GEMINI_API_KEY")
    openai_api_key: str = Field(default="", env="OPENAI_API_KEY")
    hf_token: str = Field(default="", env="HF_TOKEN")
    ollama_base_url: str = Field(default="http://localhost:11434", env="OLLAMA_BASE_URL")
    
    # Retry configuration
    max_retries: int = 3  # Maximum retry attempts
    initial_delay: float = 1.0  # Initial retry delay in seconds
    max_delay: float = 10.0  # Maximum retry delay in seconds
    exponential_base: float = 2.0  # Exponential backoff base
    
    # Fallback configuration
    enable_fallback: bool = True  # Enable fallback strategy
    fallback_providers: List[str] = ["gemini", "huggingface", "ollama"]  # Fallback order


class DatabaseConfig(BaseSettings):
    """数据库配置"""
    model_config = {"env_prefix": "DB_"}
    
    host: str = "localhost"
    port: int = 5432
    name: str = "video_qa_db"
    user: str = Field(default="postgres")
    password: str = Field(default="")


class RedisConfig(BaseSettings):
    """Redis配置"""
    model_config = {"env_prefix": "REDIS_"}
    
    host: str = "localhost"
    port: int = 6379
    db: int = 0
    password: str = Field(default="")
    cache_ttl_seconds: int = 3600


class Settings:
    """全局配置管理"""
    
    def __init__(self, config_path: str = "config/config.yaml"):
        self.config_path = Path(config_path)
        self._config: Dict[str, Any] = {}
        self.load_config()
        
    def load_config(self) -> None:
        """加载配置文件"""
        if self.config_path.exists():
            with open(self.config_path, 'r', encoding='utf-8') as f:
                self._config = yaml.safe_load(f)
        
        # 替换环境变量
        self._replace_env_vars(self._config)
    
    def _replace_env_vars(self, config: Any) -> None:
        """递归替换配置中的环境变量"""
        if isinstance(config, dict):
            for key, value in config.items():
                if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
                    env_var = value[2:-1]
                    # 支持 ${VAR:-default} 格式
                    if ":-" in env_var:
                        var_name, default_val = env_var.split(":-", 1)
                        config[key] = os.getenv(var_name, default_val)
                    else:
                        config[key] = os.getenv(env_var, "")
                elif isinstance(value, (dict, list)):
                    self._replace_env_vars(value)
        elif isinstance(config, list):
            for item in config:
                self._replace_env_vars(item)
    
    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值"""
        keys = key.split('.')
        value = self._config
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
                if value is None:
                    return default
            else:
                return default
        return value


# 全局配置实例
settings = Settings()
