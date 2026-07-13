# Project Structure

仓库按“产品代码、算法训练、实验结果、文档”四类职责组织。原始视频、特征缓存、虚拟环境、模型权重和训练中间文件不进入 Git。

```text
video-qa-multimodal/
├── src/                          # 可部署的应用源码
│   ├── api/                      # FastAPI HTTP / WebSocket 接口
│   ├── cache/                    # Redis 缓存
│   ├── database/                 # SQLAlchemy 模型和 CRUD
│   ├── feature_extractor/        # CLIP / Whisper / text 特征提取
│   ├── llm_service/              # 多种 LLM 服务适配
│   ├── middleware/               # 限流和并发控制
│   ├── multimodal/               # 自研多模态核心算法
│   │   ├── fusion.py             # residual adapter / gate / attention / temporal
│   │   ├── videoqa.py            # question router / answer head / InfoNCE
│   │   ├── reranker.py           # 时序重排与 MMR
│   │   └── training.py           # 损失与训练辅助函数
│   ├── qa_module/                # 检索增强问答流程
│   ├── tasks/                    # Celery 视频处理任务
│   ├── vector_db/                # FAISS 索引和 payload
│   └── video_preprocessor/       # 视频、音频、字幕预处理
├── scripts/                      # 数据准备和训练工具
│   ├── prepare_music_avqa.py     # MUSIC-AVQA 特征库
│   ├── train_msvd_qa.py          # 通用 VideoQA benchmark 训练器
│   ├── evaluate_videoqa_checkpoint.py
│   └── train_temporal_fusion.py
├── experiments/                  # 实验编排和紧凑结果
│   ├── run_msvd_qa_ablations.py  # Q0 + A0–A9 三种子消融
│   └── music_avqa/               # CSV / JSON / Markdown 汇总
├── tests/                        # 单元、算法和集成测试
├── docs/                         # API、算法、部署、测试和运维文档
├── config/                       # YAML 配置
├── web/                          # 演示前端
├── demo_recording/               # 最终压缩演示视频
├── alembic/                      # 数据库迁移
├── k8s/                          # Kubernetes 配置
├── Dockerfile*
├── docker-compose*.yml
├── pyproject.toml
├── requirements.txt
└── README.md
```

## Git 中保留的内容

- 所有应用、算法、训练与评估源码；
- 可审查的测试；
- 消融汇总表、bootstrap 置信区间和独立复测 JSON；
- 架构、API、部署、测试文档；
- 一个经过压缩的前端演示视频。

## 仅保留在本地的内容

以下路径由 `.gitignore` 排除：

- `data/`：原始视频与预计算特征；
- `.venv/`、`node_modules/`：本地依赖；
- `checkpoints/`、`*.pt`：模型权重；
- `experiments/**/seed*/`：单次训练日志和中间 checkpoint；
- `test_videos/`、`experiments/cache/`：可再生成测试与缓存数据；
- `logs/`、`htmlcov/`、`.pytest_cache/`：运行产物。

这种划分让 GitHub 仓库保持轻量，同时保留足够的源码和统计结果供面试官审查与复现。
