# 多模态 VideoQA 算法升级说明

## 1. 这次改造解决了什么

旧链路是：CLIP 图像向量、Whisper 声学向量、SBERT 字幕向量分别做均值池化，把 384/512 维向量零填充到同一长度，再等权相加。这个实现存在三个本质问题：

1. **维度相同不等于语义空间相同。** Whisper、SBERT、CLIP 的各坐标轴没有一一对应关系，直接相加没有明确语义。
2. **等权重忽略模态质量。** ASR 失败、字幕缺失、画面重复时仍可能获得相同权重。
3. **每个 2 秒窗口相互独立。** “首先发生什么”“最终结果是什么”“有哪些应用”等问题需要时序或跨片段证据。

升级后的线上链路为：

```mermaid
flowchart LR
    V["视频帧"] --> CV["CLIP Image Tower"]
    A["音频片段"] --> W["Whisper ASR + Acoustic Encoder"]
    S["内嵌字幕"] --> CT["CLIP Text Tower"]
    W -->|"转录文本"| CT
    CV --> G["可靠性门控融合"]
    CT --> G
    W -->|"仅 learned 模式使用原始声学向量"| P["模态投影器"]
    G --> T["局部时序注意力"]
    P --> X["跨模态 Attention"] --> TT["Temporal Transformer"]
    T --> I["FAISS 粗召回"]
    TT --> I
    Q["问题向量"] --> I
    I --> R["问题意图 + 邻域支持 + MMR 时序重排"]
    R --> M["合并重叠证据片段"] --> L["多模态大模型生成答案"]
```

## 2. 两种部署模式

### 2.1 `aligned_gated`：无需训练的安全冷启动模式

这是当前配置默认启用的模式，位于 `src/multimodal/fusion.py` 的 `AlignedGatedFusion`。

- 图像、字幕、ASR 文本统一使用 CLIP 图文共享空间；
- 未成功转录的 Whisper 原始声学向量不会直接混入 CLIP 语义索引；
- 每个窗口根据模态内一致性、token 覆盖数、ASR 是否成功、字幕长度计算可靠性；
- 对可靠性做 softmax 得到动态门控权重；
- 对相邻窗口做带时间距离衰减的局部注意力，保留连续事件上下文；
- 缺失模态通过 mask 处理，不做零填充后直接相加。

这一模式修复了明显的空间错配和 ASR 空结果问题，但它仍是免训练的启发式冷启动方案，不能冒充端到端学习模型。

### 2.2 `learned`：可训练的自研融合网络

`MultimodalTemporalFusion` 与查询侧路由器包含五层算法设计：

1. **Residual Modality Adapter**：每种模态使用独立的 `LayerNorm → Linear → GELU → Linear` 学习对齐增量，并保留预训练特征的恒等捷径，避免随机 projector 在训练初期破坏 CLIP/Whisper 已有几何结构；
2. **Cross-modal Attention**：每个时间窗口内对视觉、声学、文本三个 token 做自注意力，加入模态 embedding 和连续时间编码；
3. **Reliability Gate**：将 token 表征和覆盖度、一致性、置信度三个质量特征联合输入门控网络，缺失模态在 masked softmax 中严格为 0；
4. **Temporal Transformer**：在窗口序列上建模长程依赖，并用带非零下界的融合残差保留细粒度证据，防止“完整模型”把主干权重压到零后退化成均值基线；
5. **Question-conditioned Modality Router**：索引侧保持 query-agnostic；问答侧让问题分别对视觉/音频 token 做时序注意力并路由证据。MUSIC-AVQA 的 Visual / Audio / Audio-Visual 标签只提供弱路由监督，不直接提供答案。

训练目标为：

\[
\mathcal{L}=\mathcal{L}_{answer}
+\lambda_c\mathcal{L}_{multi-positive\ InfoNCE}
+\lambda_r\mathcal{L}_{modality\ routing}
+\lambda_g\mathcal{L}_{gate\ regularization}
\]

- 多正样本 InfoNCE：一个问题允许对应多个正确时间窗口；
- modality routing：有模态类型标签时监督问题路由器；没有标签时该项自动为 0；
- gate regularization：只作为弱正则，防止早期训练永久塌缩到单一模态；
- modality dropout：训练时随机丢弃可用模态，提升字幕缺失、ASR 失败时的鲁棒性。

通用训练器仍支持带答案时间区间的 temporal localization；MUSIC-AVQA 没有时间区间标注，因此标准 benchmark 不伪造这项监督。

项目强制要求 `learned` 模式提供 checkpoint，防止随机初始化网络被误用于线上检索。

## 3. 问答端为何会更精准

旧实现虽然配置为 Top-K，但完整问答链路实际取了 50 个结果，重复且相邻的窗口会挤占图像与 prompt 上下文。新实现采用两阶段检索：

1. FAISS 召回 `4 × K` 个粗候选；
2. `TemporalCandidateReranker` 判断问题是局部、开头、结尾、全局归纳还是顺序推理；
3. 融合原始相似度、邻域证据支持度和问题时间先验；
4. 用时间版 MMR 抑制重复窗口，全局问题优先保留分散证据；
5. 合并重叠时间段，最终只将 5 个高质量证据交给多模态大模型。

向量数据库现在会保存完整特征 payload 和窗口字幕，问答 prompt 不再永远显示“无字幕文本”。旧版三字段索引仍可加载，但需要重新处理视频才能获得字幕 payload 和新融合向量。

## 4. 训练数据格式与命令

训练输入是预计算特征 JSONL，每行对应一个问题—视频样本：

```json
{
  "question_id": "q-001",
  "video_id": "video-001",
  "question_embedding": [0.01, 0.02],
  "timestamps": [1.0, 3.0, 5.0],
  "features": {
    "visual": [[0.1], [0.2], [0.3]],
    "audio": [[0.1], [0.2], [0.3]],
    "text": [[0.1], [0.2], [0.3]]
  },
  "modality_mask": [[true, true, false], [true, true, true], [true, false, true]],
  "quality": [[[1.0, 0.8, 0.9], [1.0, 0.7, 0.8], [0.0, 0.0, 0.0]]],
  "positive_mask": [false, true, true]
}
```

示例数组被缩短了；真实 question/output 维度默认是 512，各模态输入维度由首个样本自动推断。

先按 `video_id` 划分，不能把同一个视频的不同问题随机分到训练集和验证集：

```powershell
python scripts/split_videoqa_annotations.py data/annotations.json data/splits --video-key video_id --seed 2026
```

训练：

```powershell
python -m scripts.train_temporal_fusion `
  --train data/features/train.jsonl `
  --validation data/features/validation.jsonl `
  --output checkpoints/temporal_fusion.pt `
  --epochs 20 --seed 2026
```

启用 checkpoint：

```powershell
$env:FUSION_CHECKPOINT="checkpoints/temporal_fusion.pt"
# config/config.yaml: feature_fusion.mode: learned
```

### 4.1 标准数据审计与主 benchmark

不能只看数据集名字里有“Video”就假设它包含音频。本项目实际下载并审计了公开视频文件：MSVD-QA 官方 `YouTubeClips.tar` 的抽样 100 个视频均无音轨；常用 MSRVTT-QA 公开包也只含抽帧或去音轨视频。它们可以用于视觉/时序基线，但不能用于声称“音频融合有效”。

主多模态 benchmark 因此选择 [**MUSIC-AVQA**](https://gewu-lab.github.io/MUSIC-AVQA/)：官方 train/val/test 标注、9,288 个带同步音轨的视频，问题显式标为 Visual、Audio 或 Audio-Visual。当前公开标注文件的有效规模为 train 31,927、val 4,568、test 9,129；本项目使用可逐文件校验的[公开镜像](https://huggingface.co/datasets/UnFaZeD07/Music-AVQA)。标准数据训练使用视觉 CLIP、Whisper 原始声学表示和问题文本；数据没有字幕，且对乐器演奏做 ASR 容易产生幻觉，所以 text 模态被诚实 mask，而不是制造伪字幕。

数据审计还发现，MUSIC-AVQA 发布的 train/val/test 是 **QA 条目划分**，并不是视频互斥划分：train/val、train/test、val/test 分别共享 3,808、6,389、2,296 个视频。因此本项目采用双协议报告：官方划分用于和公开工作保持可比；另把全部 QA 按 `video_id` 做确定性的 80/10/10 分组划分，用于补充评估未见视频泛化。两套结果必须分开命名，不能把补充划分冒充官方结果。

```powershell
# 在隔离环境中启用 RTX GPU
python -m venv .venv --system-site-packages
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cu128 `
  torch==2.7.1+cu128 torchvision==0.22.1+cu128 torchaudio==2.7.1+cu128

# 公共源限流时使用按字节校验、可恢复的低并发下载器
.\.venv\Scripts\python.exe scripts/download_hf_dataset_files.py `
  UnFaZeD07/Music-AVQA data/music_avqa/raw `
  --pattern "videos/*.mp4" --workers 8

# 从官方视频和 QA 标注生成紧凑、可恢复的特征库
.\.venv\Scripts\python.exe scripts/prepare_music_avqa.py --device cuda

# 可选：显存允许时先开多个互斥 cache-only worker（index 分别为 0/1/2），再执行上面的汇总命令
.\.venv\Scripts\python.exe scripts/prepare_music_avqa.py `
  --device cuda --feature-shards 3 --feature-shard-index 0 --cache-only

# 补充：生成视频完全互斥的泛化审计特征库（复用同一 feature_cache）
.\.venv\Scripts\python.exe scripts/prepare_music_avqa.py `
  --device cuda --split-mode video_disjoint --split-seed 2026 `
  --output data/music_avqa/music_avqa_video_disjoint_features.pt

# 单次完整模型训练；输出 benchmark checkpoint 和线上可加载的 fusion checkpoint
.\.venv\Scripts\python.exe scripts/train_msvd_qa.py `
  --data data/music_avqa/music_avqa_features.pt `
  --output-dir experiments/music_avqa/full_seed2026 `
  --name A9_full --device cuda --seed 2026 `
  --modalities visual audio

# Q0 + A0–A9、三个随机种子的统一消融
.\.venv\Scripts\python.exe experiments/run_msvd_qa_ablations.py `
  --profile music_avqa `
  --data data/music_avqa/music_avqa_features.pt `
  --output-dir experiments/music_avqa/ablations `
  --device cuda --seeds 2026 2027 2028 `
  --epochs 20 --patience 6 --batch-size 128 --questions-per-video 3 `
  --learning-rate 8e-4 --fusion-learning-rate 2e-4
```

预计算按视频保存 `feature_cache/*.npz`，意外中断后会从未完成的视频继续。最终 `.pt` 特征库只保存一次视频特征，不会在多个 QA 样本间重复视频数组。

标准回答指标由只用于 benchmark 的 42 类答案头给出；生产系统仍使用“learned fusion 检索证据 + 多模态 LLM 生成答案”，两者不混用。MUSIC-AVQA checkpoint 会记录 `trained_modalities=[visual,audio]`，线上加载时自动 mask 未训练的 text projector，避免随机文本投影污染检索。

旧训练器按一个问题—视频样本独立计算窗口内损失，没有真正的跨视频负样本。标准训练器改为每个 batch 内视频唯一的对称 InfoNCE，避免同一视频的不同问题互相成为假负样本，并与答案交叉熵、门控正则和 modality dropout 联合训练。

## 5. 有说服力的评测方案

### 5.1 数据规模

现有 5 个视频、15 个问题只能作为 smoke test，不能支撑算法结论。项目采用两层数据口径：

- MUSIC-AVQA：主标准集，验证真实音频—视觉融合和按模态问题类型的增益；
- MSVD-QA：静音短视频视觉基线，用于验证视觉/时序能力，不报告音频消融；
- 本地中文视频集：包含 ASR/字幕的领域测试，用于验证第三种文本模态和生成式答案链路。

报告必须写清数据版本、划分协议、随机种子、有效样本数、音轨覆盖率和失败样本处理规则。MUSIC-AVQA 的总准确率还必须按 Visual / Audio / Audio-Visual 分组，避免总体均值掩盖某个模态没有被使用。官方 QA 划分用于横向可比，视频互斥划分用于检验泛化，二者不混报。

### 5.2 指标

将“检索”和“最终回答”分开评估，才能知道错误来自哪里。

- 时间检索：Recall@1/3/5、MRR、答案区间 mIoU；
- 回答质量：Exact Match、token-level F1；开放式同义答案可额外报告一个固定模型/固定 prompt 的语义评分，但不能只报告主观 LLM 打分；
- 工程指标：特征提取耗时、P50/P95 问答时延、索引大小、GPU 峰值显存；
- 所有主指标报告按视频聚类 bootstrap 的 95% CI，避免同一视频多问题导致置信区间虚窄。

计算检索指标：

```powershell
python experiments/evaluate_videoqa_retrieval.py experiments/results/predictions.jsonl `
  --bootstrap-samples 2000 --seed 2026 `
  --output experiments/results/retrieval_report.json
```

### 5.3 必做消融

| 编号 | 配置 | 回答的问题 |
|---|---|---|
| Q0 | Question-only | 量化问题模板和答案分布带来的语言先验 |
| A0 | Visual-only mean | 无训练视觉下界 |
| A1 | Audio-only mean | 无训练音频下界 |
| A2 | Audio-Visual 等权均值 | 原始“相同维度即相同语义”的基线 |
| A3 | learned visual-only | 学习视觉 projector 的收益 |
| A4 | learned audio-only | 学习声学 projector 的收益 |
| A5 | Audio-Visual + uniform gate | 去掉可靠性门控后的结果 |
| A6 | Audio-Visual 去掉 cross-modal attention | 窗口内跨模态交互的贡献 |
| A7 | Audio-Visual 去掉 Temporal Transformer | 跨窗口时序建模的贡献 |
| A8 | Audio-Visual 去掉 question router | 问题感知模态选择的贡献 |
| A9 | 完整 Audio-Visual 模型 | residual adapter + gate + cross-modal + temporal + question router |

另外按问题类型拆分：视觉实体/动作、语音事实、OCR/字幕、时序顺序、全局归纳。只看总体平均值会掩盖模块真实作用。

### 5.4 实测结果（2026-07-13 已完成）

所有结果使用同一组冻结超参数和随机种子 2026/2027/2028。模型只按验证集选择最佳 epoch；测试集在定型后评估一次。表中为测试集答案准确率的三种子均值 ± 样本标准差。

| 配置 | 官方 QA 划分准确率 |
|---|---:|
| Q0 Question-only | 51.08% ± 0.21 |
| A0 Visual-only mean | 65.32% ± 0.29 |
| A1 Audio-only mean | 60.02% ± 0.10 |
| A2 Audio-Visual 等权均值 | 65.95% ± 0.50 |
| A3 learned visual-only | 65.69% ± 0.30 |
| A4 learned audio-only | 59.27% ± 0.25 |
| A5 uniform gate | 66.12% ± 0.69 |
| A6 no cross-modal attention | 66.28% ± 0.84 |
| A7 no Temporal Transformer | 66.66% ± 0.44 |
| A8 no question router | 66.57% ± 0.96 |
| A9 完整模型 | **66.62% ± 0.60** |

主要统计结论：

- A9 相对原始 A2 等权均值提升 **0.676 个百分点**，按 6,399 个测试视频做逐题配对、视频聚类 bootstrap 的 95% CI 为 **+0.072～+1.251**，不跨 0；相对 A0 纯视觉提升 **1.300 点**，95% CI 为 **+0.705～+1.921**。
- A9 在 Visual / Audio / Audio-Visual 问题上的准确率分别为 **71.55% / 67.35% / 64.05%**。对应路由均值为：Visual 问题 99.18% 视觉，Audio 问题 94.40% 音频，Audio-Visual 问题约 48.87% 视觉、51.13% 音频。
- A9 与 A5/A6/A7/A8 的配对区间都跨 0；A7 甚至比 A9 高 0.04 点，但差异不显著。因此不能声称每个内部模块都显著提高总体准确率。更严谨的说法是：完整架构显著优于旧式等权融合，问题路由学到了清晰的模态选择，而 temporal/cross-modal/gate 的独立总体收益在当前数据和三种子下尚未得到显著证据。
- A4 比 A1 低 0.75 点，表明对已经池化的 Whisper 声学窗口单独增加时序参数会过拟合。这是保留的负消融，不隐藏不利结果。

由于官方划分存在视频重叠，又使用视频完全互斥的 7,430 / 928 / 930 个 train/val/test 视频做补充审计：

| 配置 | 视频互斥划分准确率 |
|---|---:|
| Q0 Question-only | 51.37% ± 0.23 |
| A0 Visual-only mean | 64.31% ± 0.42 |
| A2 Audio-Visual 等权均值 | 64.92% ± 0.43 |
| A9 完整模型 | **65.96% ± 0.14** |

A9 相对 A2 在视频互斥协议仍提升 **1.039 个百分点**，按 930 个测试视频聚类的 95% CI 为 **+0.183～+1.948**，不跨 0。严格划分下 A9 的 Visual / Audio / Audio-Visual 准确率为 71.52% / 66.67% / 62.92%，路由分别集中到正确模态，说明官方划分的提升不是单纯由同视频重叠造成。

验证集选择并独立重新加载复测的 checkpoint：

- `checkpoints/music_avqa_videoqa_best.pt`：所有 learned 配置中验证集最优的 A8 seed2027，val 67.43%，独立 test 67.59%，Top-5 97.94%；适合作为当前准确率优先的 benchmark checkpoint。
- `checkpoints/music_avqa_videoqa_full_router.pt`：完整 A9 中验证集最优的 seed2027，val 66.79%，独立 test 67.01%，Top-5 98.05%；适合作为带问题路由解释的完整架构 checkpoint。
- 对应线上融合权重为 `checkpoints/music_avqa_temporal_fusion_best.pt` 和 `checkpoints/music_avqa_temporal_fusion_full_router.pt`。所有 checkpoint 都记录 `trained_modalities=[visual,audio]`，加载时会 mask 本 benchmark 未训练的 text 分支。

完整机器可读结果、逐题预测和统计表分别位于 `experiments/music_avqa/ablations/`、`experiments/music_avqa/video_disjoint/`，独立复测结果为 `experiments/music_avqa/independent_eval_best.json` 与 `experiments/music_avqa/independent_eval_full_router.json`。MUSIC-AVQA 没有字幕，因此这些实验只证明视觉—声学融合；生产系统的字幕/ASR 文本分支仍需在本地中文数据上单独验证。

## 6. 面试时的讲解主线

可以按下面 90 秒版本讲，不要从“我调用了三个模型”开始：

> 我做的是一个长视频开放式问答系统。第一版的主要失败不在生成模型，而在证据检索：三个 encoder 的向量虽然被补成了相同维度，但坐标空间并不对齐，等权融合后字幕和音频信号常常失效；同时独立的 2 秒窗口无法处理顺序和全局归纳问题。
>
> 我把系统改成了两级架构。索引侧用保留预训练几何的 residual modality adapter 对齐空间，在窗口内做带质量特征的 masked cross-modal attention，再用 Temporal Transformer 建模窗口序列；查询侧只对少量候选运行 question-conditioned modality router。训练联合答案交叉熵、多正样本对比、弱路由监督、门控正则和 modality dropout。线上没有 checkpoint 时不会使用随机网络，而是走共享 CLIP 空间、可靠性门控和局部时序注意力的安全降级路径。
>
> 查询侧先用 FAISS 粗召回，再根据问题属于开头、结尾、全局还是顺序推理进行时序重排，用 MMR 去掉相邻重复窗口，把少量高质量证据帧和 ASR 字幕交给多模态大模型。评测上我先遵循 MUSIC-AVQA 官方 QA 划分保证结果可比，同时主动审计出它存在跨集合视频重叠，所以又补充了按 video_id 分组的互斥划分来检验未见视频泛化。三随机种子下，完整模型相对原始视听等权均值在官方划分提升 0.68 点、视频互斥划分提升 1.04 点，两组按视频聚类 bootstrap 的 95% 区间都不跨 0；问题路由也学到了视觉问题看视觉、音频问题听音频的清晰权重。消融同时表明 Temporal Transformer 的独立总体收益不显著，所以我把它作为可解释的负结果和后续优化方向，而不是只挑有利数字。

面试官继续追问时，应主动说明三个工程取舍：

1. 为什么索引侧不做 question-conditioned fusion：因为每个问题都重算整段视频成本过高，所以索引侧做 query-agnostic 表征，查询侧只对少量候选做 question-aware 重排；
2. 为什么 ASR 文本和原始声学分开：前者适合语义检索，后者包含语气、环境声等信息，但必须经训练投影后才能进入共同空间；
3. 为什么保留冷启动路径：没有标注数据或 checkpoint 时，随机可学习层比简单基线更危险，线上系统必须显式区分“可训练能力”和“已训练能力”。

## 7. 当前验证状态与限制

- 自研融合、损失、模态 dropout、意图识别、时序 MMR 和向量 payload 已有纯算法单元测试；
- 代码已通过 Python 静态编译；本次完整收集的可执行回归为 **550 passed、28 skipped**，覆盖率 64%。另有 7 个旧集成用例因本机 PostgreSQL 5432 服务未启动而出现 6 个 setup error 和 1 个失败；单独复跑确认均为 `connection refused`，不是本次多模态改动导致；
- `requirements.txt` 已约束 `huggingface-hub<1.0`、`numpy<2.0`，解决本项目 Transformers/SciPy 的二进制兼容问题；当前全局 Conda 环境还安装了 JAX、Label Studio、LeRobot 等互相冲突的工具，正式实验应新建独立虚拟环境；
- MUSIC-AVQA 的 9,288 个视频和 51.81 GB 文件已逐文件校验；视觉/音频特征覆盖率均为 100%。官方 Q0 + A0–A9 共 33 次训练，以及视频互斥 Q0/A0/A2/A9 共 12 次补充训练均已完成；实测数值、逐题预测、checkpoint 与配对置信区间已落盘并通过独立加载复测。
