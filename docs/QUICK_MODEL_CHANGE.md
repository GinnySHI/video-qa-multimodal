# 快速模型更改指南

## 🚀 快速开始

### 1. 查看当前配置

```bash
python scripts/change_model.py --show
```

### 2. 使用预设配置（推荐）

```bash
# 高性能配置（需要强大GPU）
python scripts/change_model.py --preset high-performance

# 平衡配置（推荐）
python scripts/change_model.py --preset balanced

# 低资源配置（CPU或小GPU）
python scripts/change_model.py --preset low-resource

# 完全本地配置（无需API密钥）
python scripts/change_model.py --preset fully-local
```

### 3. 更改单个模型

```bash
# 更改CLIP模型
python scripts/change_model.py --clip large

# 更改Whisper模型
python scripts/change_model.py --whisper medium

# 更改文本模型为中文优化版本
python scripts/change_model.py --sentence-bert chinese

# 更改大模型为本地LLaVA
python scripts/change_model.py --llm llava-7b
```

### 4. 组合更改

```bash
# 同时更改多个模型
python scripts/change_model.py --clip large --whisper medium --sentence-bert chinese
```

### 5. 切换设备

```bash
# 将所有模型切换到CPU
python scripts/change_model.py --device cpu

# 将所有模型切换到GPU
python scripts/change_model.py --device cuda
```

---

## 📝 直接编辑配置文件

编辑 `config/config.yaml`:

```yaml
models:
  # 视觉特征提取
  clip:
    model_name: "openai/clip-vit-large-patch14"  # 改这里
    embedding_dim: 768  # 更新维度
    device: "cuda"
    
  # 音频特征提取
  whisper:
    model_name: "openai/whisper-medium"  # 改这里
    device: "cuda"
    language: "zh"  # 中文
    
  # 文本特征提取
  sentence_bert:
    model_name: "BAAI/bge-large-zh-v1.5"  # 中文优化
    embedding_dim: 1024
    device: "cuda"
    
  # 多模态大模型
  multimodal_llm:
    provider: "openai"  # 或 "local"
    model_name: "gpt-4o"  # 改这里
    api_key: "${OPENAI_API_KEY}"
```

---

## 🔄 应用更改

### 方法1: 重启Docker服务

```bash
docker-compose down
docker-compose up -d
```

### 方法2: 重启Python服务

```bash
# 停止服务
pkill -f "uvicorn src.main:app"

# 启动服务
uvicorn src.main:app --host 0.0.0.0 --port 8000
```

---

## ⚠️ 重要提示

### 更改特征提取模型后

如果你更改了 CLIP、Whisper 或 Sentence-BERT 模型，**必须重新处理所有视频**：

```bash
# 重新处理所有视频
python scripts/reprocess_videos.py --all

# 或者只重新提取特征
python scripts/reprocess_videos.py --features-only
```

### 更改大模型后

如果只更改了多模态大模型（LLM），不需要重新处理视频，只需重启服务。

---

## 🎯 常见场景

### 场景1: 提高准确度

```bash
python scripts/change_model.py --preset high-performance
```

### 场景2: 降低成本（使用本地模型）

```bash
python scripts/change_model.py --preset fully-local
```

### 场景3: 优化中文处理

```bash
python scripts/change_model.py --sentence-bert chinese --whisper large
```

### 场景4: 在CPU上运行

```bash
python scripts/change_model.py --preset low-resource --device cpu
```

---

## 📊 模型对比

| 模型 | 大小 | 速度 | 准确度 | GPU内存 |
|------|------|------|--------|---------|
| **CLIP** |
| vit-base-patch32 | 小 | 快 | 中 | 2GB |
| vit-base-patch16 | 中 | 中 | 高 | 4GB |
| vit-large-patch14 | 大 | 慢 | 很高 | 8GB |
| **Whisper** |
| tiny | 39M | 很快 | 低 | 1GB |
| base | 74M | 快 | 中 | 1GB |
| small | 244M | 中 | 高 | 2GB |
| medium | 769M | 慢 | 很高 | 5GB |
| large-v3 | 1550M | 很慢 | 最高 | 10GB |
| **Sentence-BERT** |
| all-MiniLM-L6-v2 | 小 | 快 | 中 | 1GB |
| paraphrase-multilingual | 中 | 中 | 高 | 2GB |
| bge-large-zh-v1.5 | 大 | 慢 | 很高(中文) | 4GB |

---

## 🔧 故障排除

### 问题: 模型下载失败

```bash
# 使用国内镜像
export HF_ENDPOINT=https://hf-mirror.com
python scripts/change_model.py --preset balanced
```

### 问题: GPU内存不足

```bash
# 方案1: 使用小模型
python scripts/change_model.py --preset low-resource

# 方案2: 部分使用CPU
# 编辑 config/config.yaml，将某些模型的 device 改为 "cpu"
```

### 问题: API密钥错误

```bash
# 设置环境变量
export OPENAI_API_KEY="your-api-key-here"

# 或编辑 .env 文件
echo "OPENAI_API_KEY=your-api-key-here" >> .env
```

---

## 📚 更多信息

- 详细配置说明: [MODEL_CONFIGURATION.md](MODEL_CONFIGURATION.md)
- API文档: [API_GUIDE.md](API_GUIDE.md)
- 部署指南: [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)
