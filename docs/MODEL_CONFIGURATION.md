# 模型配置指南

本文档说明如何更改多模态视频问答系统中使用的各种AI模型。

## 目录

1. [配置文件位置](#配置文件位置)
2. [视觉特征提取模型 (CLIP)](#视觉特征提取模型-clip)
3. [音频特征提取模型 (Whisper)](#音频特征提取模型-whisper)
4. [文本特征提取模型 (Sentence-BERT)](#文本特征提取模型-sentence-bert)
5. [多模态大模型 (LLM)](#多模态大模型-llm)
6. [模型缓存和存储](#模型缓存和存储)

---

## 配置文件位置

主要配置文件：`config/config.yaml`

```yaml
models:
  # 视觉特征提取
  clip:
    model_name: "openai/clip-vit-base-patch32"
    device: "cuda"  # 或 "cpu"
    
  # 音频特征提取
  whisper:
    model_name: "openai/whisper-base"
    device: "cuda"
    
  # 文本特征提取
  sentence_bert:
    model_name: "sentence-transformers/all-MiniLM-L6-v2"
    device: "cuda"
    
  # 多模态大模型
  llm:
    provider: "openai"  # 或 "local"
    model_name: "gpt-4-vision-preview"
    api_key: "${OPENAI_API_KEY}"
```

---

## 视觉特征提取模型 (CLIP)

### 可用模型选项

| 模型名称 | 特征维度 | 性能 | 准确度 |
|---------|---------|------|--------|
| `openai/clip-vit-base-patch32` | 512 | 快 | 中 |
| `openai/clip-vit-base-patch16` | 512 | 中 | 高 |
| `openai/clip-vit-large-patch14` | 768 | 慢 | 很高 |

### 更改方法

**方法 1: 修改配置文件**

编辑 `config/config.yaml`:

```yaml
models:
  clip:
    model_name: "openai/clip-vit-large-patch14"  # 更改为大模型
    device: "cuda"
    embedding_dim: 768  # 更新特征维度
```

**方法 2: 使用环境变量**

```bash
export CLIP_MODEL_NAME="openai/clip-vit-large-patch14"
export CLIP_EMBEDDING_DIM=768
```

**方法 3: 代码中修改**

编辑 `src/feature_extractor/extractor.py`:

```python
class FeatureExtractor:
    def __init__(self, config: Optional[Dict] = None):
        # 更改默认模型
        self.clip_model_name = config.get("clip_model_name", "openai/clip-vit-large-patch14")
        self.clip_model = CLIPModel.from_pretrained(self.clip_model_name)
```

### 注意事项

⚠️ **重要**: 更改CLIP模型后需要：
1. 重新提取所有视频的视觉特征
2. 更新向量数据库的索引维度
3. 清除旧的特征缓存

---

## 音频特征提取模型 (Whisper)

### 可用模型选项

| 模型名称 | 大小 | 速度 | 准确度 | 语言支持 |
|---------|------|------|--------|---------|
| `openai/whisper-tiny` | 39M | 很快 | 低 | 多语言 |
| `openai/whisper-base` | 74M | 快 | 中 | 多语言 |
| `openai/whisper-small` | 244M | 中 | 高 | 多语言 |
| `openai/whisper-medium` | 769M | 慢 | 很高 | 多语言 |
| `openai/whisper-large-v3` | 1550M | 很慢 | 最高 | 多语言 |

### 更改方法

编辑 `config/config.yaml`:

```yaml
models:
  whisper:
    model_name: "openai/whisper-small"  # 更改为小模型
    device: "cuda"
    language: "zh"  # 指定语言可提高性能
    task: "transcribe"  # 或 "translate"
```

### 中文优化配置

```yaml
models:
  whisper:
    model_name: "openai/whisper-large-v3"
    device: "cuda"
    language: "zh"  # 中文
    initial_prompt: "以下是普通话的句子。"  # 提示词优化
```

---

## 文本特征提取模型 (Sentence-BERT)

### 可用模型选项

**英文模型:**
- `sentence-transformers/all-MiniLM-L6-v2` (384维, 快速)
- `sentence-transformers/all-mpnet-base-v2` (768维, 准确)
- `sentence-transformers/all-roberta-large-v1` (1024维, 最准确)

**多语言模型 (推荐中文):**
- `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384维)
- `sentence-transformers/paraphrase-multilingual-mpnet-base-v2` (768维)
- `BAAI/bge-large-zh-v1.5` (1024维, 中文优化)

### 更改为中文优化模型

编辑 `config/config.yaml`:

```yaml
models:
  sentence_bert:
    model_name: "BAAI/bge-large-zh-v1.5"  # 中文优化
    device: "cuda"
    embedding_dim: 1024
    normalize_embeddings: true
```

### 使用本地模型

```yaml
models:
  sentence_bert:
    model_name: "/path/to/local/model"  # 本地路径
    device: "cuda"
```

---

## 多模态大模型 (LLM)

### 选项 1: OpenAI GPT-4V (推荐)

**配置:**

```yaml
models:
  llm:
    provider: "openai"
    model_name: "gpt-4-vision-preview"  # 或 "gpt-4o"
    api_key: "${OPENAI_API_KEY}"
    max_tokens: 500
    temperature: 0.7
    timeout: 30
```

**环境变量:**

```bash
export OPENAI_API_KEY="sk-your-api-key-here"
```

### 选项 2: 本地 LLaVA 模型

**配置:**

```yaml
models:
  llm:
    provider: "local"
    model_name: "liuhaotian/llava-v1.5-7b"  # 或 13b
    device: "cuda"
    load_in_8bit: true  # 量化以节省内存
    max_new_tokens: 500
```

**支持的本地模型:**
- `liuhaotian/llava-v1.5-7b` (7B参数)
- `liuhaotian/llava-v1.5-13b` (13B参数)
- `liuhaotian/llava-v1.6-vicuna-7b` (最新版本)

### 选项 3: 其他API服务

**Azure OpenAI:**

```yaml
models:
  llm:
    provider: "azure"
    model_name: "gpt-4-vision"
    api_key: "${AZURE_OPENAI_KEY}"
    api_base: "https://your-resource.openai.azure.com/"
    api_version: "2024-02-15-preview"
```

**国内大模型 (如智谱AI):**

```yaml
models:
  llm:
    provider: "zhipu"
    model_name: "glm-4v"
    api_key: "${ZHIPU_API_KEY}"
```

---

## 模型缓存和存储

### 设置模型缓存目录

```yaml
models:
  cache_dir: "/path/to/model/cache"  # 默认: ~/.cache/huggingface
  local_files_only: false  # true = 仅使用本地缓存
```

### 预下载模型

```bash
# 下载所有模型到本地
python scripts/download_models.py --all

# 下载特定模型
python scripts/download_models.py --model clip --model whisper
```

### 清除模型缓存

```bash
# 清除Hugging Face缓存
rm -rf ~/.cache/huggingface/hub

# 清除特征缓存
python scripts/clear_feature_cache.py
```

---

## 完整配置示例

### 高性能配置 (GPU + 大模型)

```yaml
models:
  clip:
    model_name: "openai/clip-vit-large-patch14"
    device: "cuda"
    embedding_dim: 768
    
  whisper:
    model_name: "openai/whisper-large-v3"
    device: "cuda"
    language: "zh"
    
  sentence_bert:
    model_name: "BAAI/bge-large-zh-v1.5"
    device: "cuda"
    embedding_dim: 1024
    
  llm:
    provider: "openai"
    model_name: "gpt-4o"
    api_key: "${OPENAI_API_KEY}"
```

### 低资源配置 (CPU + 小模型)

```yaml
models:
  clip:
    model_name: "openai/clip-vit-base-patch32"
    device: "cpu"
    embedding_dim: 512
    
  whisper:
    model_name: "openai/whisper-tiny"
    device: "cpu"
    
  sentence_bert:
    model_name: "sentence-transformers/all-MiniLM-L6-v2"
    device: "cpu"
    embedding_dim: 384
    
  llm:
    provider: "openai"
    model_name: "gpt-4-vision-preview"
    api_key: "${OPENAI_API_KEY}"
```

### 完全本地配置 (无API调用)

```yaml
models:
  clip:
    model_name: "openai/clip-vit-base-patch32"
    device: "cuda"
    
  whisper:
    model_name: "openai/whisper-base"
    device: "cuda"
    
  sentence_bert:
    model_name: "sentence-transformers/paraphrase-multilingual-mpnet-base-v2"
    device: "cuda"
    
  llm:
    provider: "local"
    model_name: "liuhaotian/llava-v1.5-7b"
    device: "cuda"
    load_in_8bit: true
```

---

## 应用配置更改

### 方法 1: 重启服务

```bash
# 停止服务
docker-compose down

# 应用新配置
docker-compose up -d
```

### 方法 2: 热重载 (部分支持)

```bash
# 重新加载配置
curl -X POST http://localhost:8000/api/admin/reload-config
```

### 方法 3: 重新处理视频

如果更改了特征提取模型，需要重新处理所有视频：

```bash
python scripts/reprocess_videos.py --all
```

---

## 性能对比

| 配置 | 处理速度 | 准确度 | GPU内存 | 成本 |
|------|---------|--------|---------|------|
| 高性能 | 慢 | 最高 | 16GB+ | 高 |
| 平衡 | 中 | 高 | 8GB | 中 |
| 低资源 | 快 | 中 | 4GB | 低 |
| 完全本地 | 中 | 高 | 12GB | 无API成本 |

---

## 故障排除

### 问题 1: 模型下载失败

```bash
# 使用镜像源
export HF_ENDPOINT=https://hf-mirror.com
pip install -U huggingface_hub
```

### 问题 2: GPU内存不足

```yaml
models:
  clip:
    device: "cpu"  # 将部分模型移到CPU
  whisper:
    device: "cuda"
  llm:
    load_in_8bit: true  # 启用量化
```

### 问题 3: 特征维度不匹配

```bash
# 清除向量数据库并重建
python scripts/rebuild_vector_db.py
```

---

## 相关文档

- [API文档](API_GUIDE.md)
- [部署指南](DEPLOYMENT_GUIDE.md)
- [性能优化](OPERATIONS_MANUAL.md)
- [故障排除](TROUBLESHOOTING.md)
