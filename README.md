# Multimodal VideoQA — 可训练的多模态视频问答系统

一个面向长视频问答的完整工程项目：从视频解码、视觉/声学/字幕特征提取，到可训练多模态融合、问题感知证据检索，再到多模态大模型生成答案。项目重点不是简单调用 CLIP 和 Whisper，而是解决**异构特征空间对齐、模态可靠性、跨窗口时序建模和问题条件模态选择**。

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.x-EE4C2C.svg)](https://pytorch.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-API-009688.svg)](https://fastapi.tiangolo.com/)
[![Tests](https://img.shields.io/badge/tests-550%20passed-brightgreen.svg)](#测试与复现)

> Portfolio note: the repository contains reproducible training/evaluation code and compact experiment summaries. Raw videos, feature caches and model weights are intentionally excluded from Git.

## 结果概览

主实验使用 [MUSIC-AVQA](https://gewu-lab.github.io/MUSIC-AVQA/) 的 9,288 个带同步音轨视频。共完成官方协议 11 组配置 × 3 随机种子，以及视频互斥协议 4 组配置 × 3 随机种子。

| 协议 | Question-only | Visual mean | Audio-Visual mean | Full model |
|---|---:|---:|---:|---:|
| 官方 QA 划分 | 51.08% ± 0.21 | 65.32% ± 0.29 | 65.95% ± 0.50 | **66.62% ± 0.60** |
| 视频互斥划分 | 51.37% ± 0.23 | 64.31% ± 0.42 | 64.92% ± 0.43 | **65.96% ± 0.14** |

- 官方协议：完整模型相对等权均值提升 **0.676 个百分点**，按 6,399 个测试视频聚类的 95% CI 为 **+0.072～+1.251**。
- 视频互斥协议：提升 **1.039 个百分点**，按 930 个未见测试视频聚类的 95% CI 为 **+0.183～+1.948**。
- 问题路由器在视觉问题上平均分配 99.18% 视觉权重，在音频问题上分配 94.40% 音频权重。
- 消融没有被选择性隐藏：移除 Temporal Transformer 的 A7 为 66.66%，与完整模型差异不显著；learned audio-only 也出现过拟合。这些负结果记录在实验报告中。

完整表格：[官方消融报告](experiments/music_avqa/ablations/ablation_report.md) · [视频互斥报告](experiments/music_avqa/video_disjoint/ablation_report.md) · [算法设计与实验说明](docs/MULTIMODAL_ALGORITHM_UPGRADE.md)

## 为什么不是“调用三个编码器”

旧方案把 CLIP、Whisper、字幕编码器的向量零填充到相同维度后直接求平均。维度相同并不代表坐标空间语义对齐，而且固定权重无法处理无音轨、ASR 失败或画面重复。

本项目实现了以下可训练结构：

1. **Residual Modality Adapter**：为视觉和声学特征学习残差对齐，同时保留预训练表示的几何结构。
2. **Masked Cross-modal Attention**：在时间窗口内建模视觉—音频交互，缺失模态通过 mask 处理。
3. **Reliability Gate**：结合特征内容、覆盖度、一致性和置信度动态计算模态权重。
4. **Temporal Transformer**：建模跨窗口依赖，并保留非零预训练残差路径。
5. **Question-conditioned Router**：根据问题分别聚合视觉/音频证据，只在候选片段上执行，兼顾精度和推理成本。
6. **联合训练目标**：答案交叉熵、多正样本 InfoNCE、弱路由监督、门控正则和 modality dropout。

```mermaid
flowchart LR
    V["Video frames"] --> CLIP["CLIP image encoder"]
    A["Audio windows"] --> WHISPER["Whisper acoustic encoder"]
    S["Subtitle / ASR text"] --> TEXT["CLIP text encoder"]
    CLIP --> ADAPTER["Residual modality adapters"]
    WHISPER --> ADAPTER
    TEXT --> ADAPTER
    ADAPTER --> CROSS["Masked cross-modal attention"]
    CROSS --> GATE["Reliability gate"]
    GATE --> TEMP["Temporal Transformer"]
    TEMP --> INDEX["FAISS coarse retrieval"]
    Q["Question"] --> ROUTER["Question-conditioned router"]
    INDEX --> ROUTER
    ROUTER --> MMR["Temporal rerank + MMR"]
    MMR --> LLM["Multimodal LLM answer"]
```

核心实现：

- [`src/multimodal/fusion.py`](src/multimodal/fusion.py)：残差适配、跨模态注意力、可靠性门控与时序融合。
- [`src/multimodal/videoqa.py`](src/multimodal/videoqa.py)：问题条件路由、分类头和多正样本对比损失。
- [`src/multimodal/reranker.py`](src/multimodal/reranker.py)：问题意图时序重排和 MMR 去重。
- [`scripts/train_msvd_qa.py`](scripts/train_msvd_qa.py)：标准 VideoQA 训练、早停、bootstrap CI 与 checkpoint 导出。
- [`experiments/run_msvd_qa_ablations.py`](experiments/run_msvd_qa_ablations.py)：Q0 + A0–A9 多随机种子消融编排。

## 系统能力

- 视频上传、异步解码和处理状态推送
- CLIP 视觉、Whisper 声学、字幕/ASR 文本特征
- 冷启动可靠性门控与 learned fusion 两种部署模式
- FAISS 粗召回、问题感知重排、相邻片段去重
- GLM / Gemini / OpenAI-compatible / Ollama 服务适配
- FastAPI、Celery、Redis、PostgreSQL、Docker Compose
- Prometheus 指标、限流、缓存和 WebSocket 进度

前端功能演示：[demo_recording/frontend_feature_demo_bupt2025.mp4](demo_recording/frontend_feature_demo_bupt2025.mp4)

## 项目结构

```text
.
├── src/
│   ├── multimodal/          # 自研融合、训练损失和证据重排
│   ├── video_preprocessor/  # 视频、音频、字幕预处理
│   ├── feature_extractor/   # CLIP / Whisper / text 特征
│   ├── vector_db/           # FAISS 索引与 payload
│   ├── qa_module/           # 检索增强问答编排
│   ├── api/                 # FastAPI 路由
│   └── tasks/               # Celery 异步任务
├── scripts/                 # 数据准备、训练、checkpoint 独立评估
├── experiments/             # 消融脚本与紧凑结果摘要
├── tests/                   # 单元、集成和算法测试
├── docs/                    # API、部署、算法与运维文档
├── config/                  # 应用和模型配置
├── web/                     # 演示前端
├── docker-compose.yml
└── README.md
```

详细说明见 [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md)。数据、虚拟环境、训练中间 checkpoint、缓存和原始测试视频均通过 `.gitignore` 排除。

## 快速开始

### 本地运行

```bash
git clone https://github.com/GinnySHI/video-qa-multimodal.git
cd video-qa-multimodal

python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn src.main:app --reload --port 8000
```

另开终端启动异步 Worker：

```bash
celery -A src.celery_app worker --loglevel=info
```

API 文档位于 `http://localhost:8000/docs`。

### Docker Compose

```bash
cp .env.example .env
docker compose up -d
```

## 标准数据训练与消融

原始 MUSIC-AVQA 数据不会上传到仓库。准备好官方视频和标注后：

```powershell
# 提取 CLIP 视觉窗口与 Whisper 声学窗口
.\.venv\Scripts\python.exe scripts/prepare_music_avqa.py --device cuda

# 三随机种子的完整消融
.\.venv\Scripts\python.exe experiments/run_msvd_qa_ablations.py `
  --profile music_avqa `
  --data data/music_avqa/music_avqa_features.pt `
  --output-dir experiments/music_avqa/ablations `
  --device cuda --seeds 2026 2027 2028 `
  --epochs 20 --patience 6 --batch-size 128 --questions-per-video 3 `
  --learning-rate 8e-4 --fusion-learning-rate 2e-4
```

单个 checkpoint 可独立重新加载评估：

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_videoqa_checkpoint.py `
  --data data/music_avqa/music_avqa_features.pt `
  --checkpoint checkpoints/music_avqa_videoqa_full_router.pt `
  --output experiments/music_avqa/independent_eval.json `
  --device cuda
```

模型权重不提交 Git；训练脚本会输出 benchmark checkpoint 和可供线上特征提取器加载的 fusion checkpoint。

## 测试与复现

```bash
pytest -q
```

当前本地收集结果：**550 passed、28 skipped，覆盖率 64%**。另有 7 个旧 PostgreSQL 集成用例在数据库服务未启动时会报告 connection refused；新增多模态架构、MUSIC-AVQA 数据准备和训练管线测试均通过。

关键算法测试：

```bash
pytest -q tests/test_multimodal_architecture.py \
  tests/test_msvd_training_pipeline.py \
  tests/test_music_avqa_preparation.py
```

## 已知边界

- MUSIC-AVQA 没有字幕，标准 benchmark 只验证视觉—声学融合；字幕/ASR 文本分支需要领域数据单独评估。
- 官方数据是 QA 条目划分而非视频互斥划分，因此本项目额外报告按 `video_id` 分组的严格协议，不混淆两套结果。
- 检索指标和答案准确率分开报告；模板化问题上的跨视频 Recall 不作为主要卖点。
- 当前实验支持 42 类标准答案头；生产链路仍采用“证据检索 + 多模态 LLM 生成答案”。

## 文档

- [多模态算法升级与面试讲解](docs/MULTIMODAL_ALGORITHM_UPGRADE.md)
- [API 指南](docs/API_GUIDE.md)
- [部署指南](docs/DEPLOYMENT_GUIDE.md)
- [模型配置](docs/MODEL_CONFIGURATION.md)
- [测试指南](docs/TESTING_GUIDE.md)
- [故障排查](docs/TROUBLESHOOTING.md)

## License

MIT
