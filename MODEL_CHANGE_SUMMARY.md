# 模型更改总结

## ✅ 已创建的文档和工具

我已经为你创建了完整的模型配置系统：

### 📚 文档
1. **docs/MODEL_CONFIGURATION.md** - 详细的模型配置指南
2. **docs/QUICK_MODEL_CHANGE.md** - 快速更改指南

### 🛠️ 工具
1. **scripts/change_model.py** - 模型配置更改工具

---

## 🚀 三种更改模型的方法

### 方法1: 使用命令行工具（最简单）

```bash
# 查看当前配置
python scripts/change_model.py --show

# 使用预设配置
python scripts/change_model.py --preset high-performance  # 高性能
python scripts/change_model.py --preset balanced          # 平衡
python scripts/change_model.py --preset low-resource      # 低资源
python scripts/change_model.py --preset fully-local       # 完全本地

# 更改单个模型
python scripts/change_model.py --clip large               # 大CLIP模型
python scripts/change_model.py --whisper medium           # 中等Whisper
python scripts/change_model.py --sentence-bert chinese    # 中文优化
python scripts/change_model.py --llm llava-7b             # 本地LLaVA

# 组合更改
python scripts/change_model.py --clip large --whisper medium --sentence-bert chinese
```

### 方法2: 直接编辑配置文件

编辑 `config/config.yaml`:

```yaml
models:
  clip:
    model_name: "openai/clip-vit-large-patch14"  # 改这里
    embedding_dim: 768                            # 更新维度
    
  whisper:
    model_name: "openai/whisper-medium"           # 改这里
    
  sentence_bert:
    model_name: "BAAI/bge-large-zh-v1.5"         # 中文优化
    embedding_dim: 1024
    
  multimodal_llm:
    provider: "openai"                            # 或 "local"
    model_name: "gpt-4o"                          # 改这里
```

### 方法3: 使用环境变量

```bash
export CLIP_MODEL_NAME="openai/clip-vit-large-patch14"
export WHISPER_MODEL_NAME="openai/whisper-medium"
export LLM_MODEL_NAME="gpt-4o"
```

---

## 📋 可用的模型选项

### CLIP (视觉特征)
- `tiny` → openai/clip-vit-base-patch32 (512维, 快)
- `base` → openai/clip-vit-base-patch16 (512维, 中)
- `large` → openai/clip-vit-large-patch14 (768维, 慢但准确)

### Whisper (音频特征)
- `tiny` → openai/whisper-tiny (39M, 很快)
- `base` → openai/whisper-base (74M, 快)
- `small` → openai/whisper-small (244M, 中)
- `medium` → openai/whisper-medium (769M, 慢)
- `large` → openai/whisper-large-v3 (1550M, 最准确)

### Sentence-BERT (文本特征)
- `mini` → all-MiniLM-L6-v2 (384维, 快)
- `base` → all-mpnet-base-v2 (768维, 准确)
- `multilingual` → paraphrase-multilingual-mpnet-base-v2 (768维, 多语言)
- `chinese` → BAAI/bge-large-zh-v1.5 (1024维, 中文优化)

### 多模态大模型
- `gpt4v` → GPT-4 Vision (OpenAI API)
- `gpt4o` → GPT-4o (OpenAI API, 最新)
- `llava-7b` → LLaVA 1.5 7B (本地, 7B参数)
- `llava-13b` → LLaVA 1.5 13B (本地, 13B参数)

---

## 🎯 推荐配置

### 中文视频问答（推荐）
```bash
python scripts/change_model.py \
  --clip base \
  --whisper medium \
  --sentence-bert chinese \
  --llm gpt4o
```

### 高性能（需要强大GPU）
```bash
python scripts/change_model.py --preset high-performance
```

### 完全本地（无需API）
```bash
python scripts/change_model.py --preset fully-local
```

### 低成本（CPU运行）
```bash
python scripts/change_model.py --preset low-resource --device cpu
```

---

## ⚠️ 重要提示

### 1. 更改特征提取模型后必须重新处理视频

```bash
# 重新处理所有视频
python scripts/reprocess_videos.py --all
```

### 2. 更改大模型后只需重启服务

```bash
docker-compose restart
# 或
uvicorn src.main:app --reload
```

### 3. 检查GPU内存

不同模型需要不同的GPU内存：
- 低资源配置: 4GB
- 平衡配置: 8GB
- 高性能配置: 16GB+

---

## 📖 快速示例

### 示例1: 从默认配置切换到高性能

```bash
# 1. 查看当前配置
python scripts/change_model.py --show

# 2. 应用高性能预设
python scripts/change_model.py --preset high-performance

# 3. 重新处理视频
python scripts/reprocess_videos.py --all

# 4. 重启服务
docker-compose restart
```

### 示例2: 只更改大模型

```bash
# 1. 更改为GPT-4o
python scripts/change_model.py --llm gpt4o

# 2. 设置API密钥
export OPENAI_API_KEY="your-key-here"

# 3. 重启服务（不需要重新处理视频）
docker-compose restart
```

### 示例3: 切换到本地模型

```bash
# 1. 应用完全本地配置
python scripts/change_model.py --preset fully-local

# 2. 下载模型（首次运行会自动下载）
python scripts/download_models.py --all

# 3. 重新处理视频
python scripts/reprocess_videos.py --all

# 4. 重启服务
docker-compose restart
```

---

## 🔍 查看更多信息

- **详细配置**: 查看 `docs/MODEL_CONFIGURATION.md`
- **快速指南**: 查看 `docs/QUICK_MODEL_CHANGE.md`
- **API文档**: 查看 `docs/API_GUIDE.md`
- **部署指南**: 查看 `docs/DEPLOYMENT_GUIDE.md`

---

## 💡 提示

1. 使用 `--show` 参数随时查看当前配置
2. 预设配置是最简单的方式
3. 中文视频建议使用 `chinese` 文本模型和 `large` Whisper模型
4. 本地模型首次运行会自动下载，需要时间和网络
5. 更改配置后记得重启服务

---

## 🆘 需要帮助？

如果遇到问题，查看：
- `docs/TROUBLESHOOTING.md` - 故障排除指南
- `docs/OPERATIONS_MANUAL.md` - 运维手册
