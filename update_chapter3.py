"""
修改论文第三章：系统需求分析与总体设计
基于实际代码实现，完善第三章内容
"""
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import copy

INPUT_PATH  = r'E:\grade4second\毕设\论文_最终版.docx'
OUTPUT_PATH = r'E:\grade4second\毕设\论文_最终版_v2.docx'

doc = Document(INPUT_PATH)

# ── 找到第三章段落范围 ──────────────────────────────────────────────
ch3_start = ch3_end = None
for i, p in enumerate(doc.paragraphs):
    t = p.text.strip()
    if ch3_start is None and '第三章' in t and len(t) > 3:
        ch3_start = i
    elif ch3_start is not None and '第四章' in t and len(t) > 3:
        ch3_end = i
        break

print(f"第三章段落范围: {ch3_start} ~ {ch3_end}")

# ── 删除第三章旧段落（保留第四章标题） ────────────────────────────────
# 我们用 XML 操作：先拿到 body element，再删除
body = doc.element.body
paras = body.findall(qn('w:p'))

# 收集要删除的 XML 节点（第三章所有段落，不含第四章）
to_remove = []
for i in range(ch3_start, ch3_end):
    to_remove.append(paras[i])

for node in to_remove:
    body.remove(node)

# 重新获取段落列表（删除后索引变了）
paras_new = body.findall(qn('w:p'))
# 第四章现在的索引变为 ch3_start
insert_before = paras_new[ch3_start]

# ── 辅助函数：在指定节点前插入新段落 ─────────────────────────────────
def insert_paragraph_before(ref_node, text, style_name='Normal'):
    """在 ref_node 之前插入一个段落，返回段落对象"""
    new_p = OxmlElement('w:p')
    ref_node.addprevious(new_p)
    # 找到该新 p 在 doc.paragraphs 中的位置并包装
    # 直接用 document 的 add_paragraph 再移动
    return new_p

# 更简便的方式：构建段落列表，然后批量插入
def make_para(doc_obj, text, style='Normal', bold=False, indent_cm=0):
    """创建一个段落 XML element"""
    p = doc_obj.add_paragraph(style=style)
    run = p.add_run(text)
    run.bold = bold
    if indent_cm:
        p.paragraph_format.left_indent = Cm(indent_cm)
    return p._element

# 我们改用"先在文档末尾添加，然后移动"的策略代替逐一insert
# 更稳妥的做法：收集所有新段落的 XML，然后在 insert_before 前逐一插入

new_elements = []  # 存放 (xml_element,) 列表，按顺序

def add_heading1(text):
    """章标题（一级标题）"""
    p = doc.add_paragraph(style='Heading 1')
    p.add_run(text)
    new_elements.append(p._element)

def add_heading2(text):
    """节标题（二级标题）"""
    p = doc.add_paragraph(style='Heading 2')
    p.add_run(text)
    new_elements.append(p._element)

def add_heading3(text):
    """小节标题（三级标题）"""
    p = doc.add_paragraph(style='Heading 3')
    p.add_run(text)
    new_elements.append(p._element)

def add_normal(text, indent=True):
    """正文段落，首行缩进2字符"""
    p = doc.add_paragraph(style='Normal')
    run = p.add_run(text)
    if indent:
        p.paragraph_format.first_line_indent = Pt(21)  # 约两字符
    new_elements.append(p._element)

def add_list_item(text, level=1):
    """列表条目"""
    p = doc.add_paragraph(style='Normal')
    p.paragraph_format.left_indent = Cm(level * 0.74)
    p.add_run(text)
    new_elements.append(p._element)

def add_table_caption(text):
    p = doc.add_paragraph(style='Normal')
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(text)
    run.bold = True
    new_elements.append(p._element)

def add_formula(text):
    p = doc.add_paragraph(style='Normal')
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(text)
    new_elements.append(p._element)

def add_blank():
    p = doc.add_paragraph(style='Normal')
    new_elements.append(p._element)

# ══════════════════════════════════════════════════════════════════════
#  开始构建第三章内容
# ══════════════════════════════════════════════════════════════════════

# ── 章标题 ────────────────────────────────────────────────────────────
add_heading1("第三章 系统需求分析与总体设计")
add_normal("本章从功能需求与非功能需求两个维度对系统进行全面分析；随后从宏观层面给出系统总体架构、核心数据模型设计及关键算法设计方案，为第四章各模块的详细实现提供设计依据。")

# ── 3.1 功能需求分析 ──────────────────────────────────────────────────
add_heading2("3.1 功能需求分析")

add_heading3("3.1.1 视频管理需求")
add_normal("系统需支持用户上传、查询和删除视频，具体要求如下：")
add_list_item("（1）支持MP4、AVI、MOV、MKV、TS及M2TS等主流视频格式上传，单文件大小限制为2 GB；超出限制或格式不受支持时返回明确的错误提示，HTTP状态码为400。")
add_list_item("（2）上传成功后自动生成全局唯一的UUID作为视频标识符（video_id），避免文件名冲突，原始视频文件以UUID为文件名持久化至data/videos/目录。")
add_list_item("（3）视频生命周期包含四种状态：UPLOADING（上传中）、PROCESSING（处理中）、READY（就绪）、FAILED（失败）；提供RESTful状态查询接口，并通过WebSocket端点（/ws/videos/{video_id}/status）每2秒推送一次实时状态，处理完成或失败后服务端主动关闭连接。")
add_list_item("（4）支持视频删除操作，级联清除PostgreSQL中的视频记录、FAISS向量索引中的对应向量及Pickle元数据，以及Redis中与该视频相关的全部问答缓存。")

add_heading3("3.1.2 视频预处理需求")
add_list_item("（1）自动提取视频元数据，包括时长（秒）、分辨率（宽×高）、帧率（fps）、编码格式（codec）及比特率（bitrate），使用FFmpeg的probe接口解析，结果写入PostgreSQL数据库。")
add_list_item("（2）按自适应帧率策略提取关键帧：短视频（时长<30 s）取1 fps，中等视频（30~120 s）取0.5 fps，长视频（>120 s）动态调整以不超过1 000帧上限；通过OpenCV逐时间戳定位读帧（CAP_PROP_POS_MSEC），每帧编码为JPEG字节数组；提取的帧序列须按时间戳严格递增排列。")
add_list_item("（3）若视频包含音频轨道，以FFmpeg管道将音频转换为WAV/PCM格式（采样率保持原始，16位立体声），按2秒窗口切分为音频分段，每段以字节数组形式存储，供Whisper特征提取使用；若无音频轨道则跳过此步骤。")
add_list_item("（4）支持SRT、VTT格式外部字幕文件解析；若无外部字幕文件，则尝试使用FFmpeg提取视频内嵌字幕流（转为临时SRT后解析）；字幕条目以（start_time, end_time, text）三元组形式保存。")

add_heading3("3.1.3 多模态特征提取与存储需求")
add_list_item("（1）视觉特征：使用CLIP（ViT-B/32，openai/clip-vit-base-patch32）对关键帧批量编码（batch_size=32），调用get_image_features后进行L2归一化，产生512维特征向量。")
add_list_item("（2）音频特征：使用Whisper-base（openai/whisper-base）对每个2秒音频分段编码，对编码器最后一层隐藏状态（encoder.last_hidden_state）执行均值池化，经L2归一化产生512维特征向量；同步调用generate()获取语音转录文本，供字幕缺失场景使用。")
add_list_item("（3）文本特征：使用Sentence-BERT（all-MiniLM-L6-v2）对字幕/转录文本批量编码，调用encode(normalize_embeddings=True)直接返回L2归一化后的384维特征向量。")
add_list_item("（4）特征融合：以2秒为时间窗口对三路模态均值向量进行等权注意力融合，缺失模态权重置零并归一化，尾部零填充至512维后进行L2归一化，生成统一多模态向量。")
add_list_item("（5）向量存储：将融合向量批量写入FAISS IndexFlatIP索引，同时维护metadata（FAISS索引ID→(video_id, timestamp, feature_id)）和video_to_indices（video_id→List[索引ID]）两张字典映射；支持索引的磁盘持久化（save_index/load_index）。")

add_heading3("3.1.4 视频问答需求")
add_list_item("（1）问题输入验证：接受10~500字符的自然语言问题；对空问题、纯空白字符及包含SQL注入（UNION SELECT、DROP TABLE等）、XSS（<script>、onerror=等）或提示词注入（ignore previous/forget previous等）模式的问题予以拒绝，返回400错误。")
add_list_item("（2）问题编码：使用与视觉特征提取相同的CLIP文本编码器（get_text_features，最大77 token），将问题编码为512维L2归一化向量，保证问题向量与视频特征向量处于同一语义空间。")
add_list_item("（3）相关片段检索：在FAISS全量索引上执行精确内积搜索，再按video_id过滤，取相似度最高的Top-5片段（qa.top_k_segments=5）；以命中时间戳为中心前后各扩展2秒（qa.segment_context_seconds=2）作为片段范围，确保不超出视频总时长。")
add_list_item("（4）答案生成：从视频文件实时提取各片段中间帧（优先FFmpeg管道，回退OpenCV），最多取3个片段关键帧与结构化提示词联合提交至GLM-4V-Flash；LLM不可用时降级为基于字幕文本的简单答案（置信度基于相关度分数计算）。")
add_list_item("（5）结果缓存与返回：答案写入Redis缓存（key由video_id+question_hash构成，TTL=3600 s）；返回结果包含答案文本、置信度分数（[0,1]范围）及相关片段列表（含start_time、end_time、relevance_score）。")

add_heading3("3.1.5 用户交互需求")
add_list_item("（1）提供单页Web前端（SPA），支持视频上传、处理进度实时查看（WebSocket推送）及多轮对话（最多保留5轮历史上下文）。")
add_list_item("（2）支持时间段选段问答：用户可通过segment_start/segment_end参数指定视频时间范围，系统仅在该时间段内检索相关片段；选段问答结果不走缓存（不同时间段缓存键相同但语义不同）。")
add_list_item("（3）支持明暗主题切换，界面适配桌面与移动设备。")

add_heading3("3.1.6 安全与运维需求")
add_list_item("（1）身份认证与权限管理：采用JWT令牌认证（HS256算法，有效期30分钟，密钥通过环境变量注入），实现基于角色的访问控制（RBAC）以区分普通用户与管理员权限。")
add_list_item("（2）访问控制：实现请求速率限制（60次/分钟、1 000次/小时），防止接口滥用；通过CORS中间件限制跨域来源。")
add_list_item("（3）监控与日志：集成Prometheus指标采集（/metrics端点，MetricsMiddleware），记录API请求数、延迟、视频处理时长等关键指标；输出JSON结构化日志，所有敏感操作均写入审计日志。")
add_list_item("（4）容器化部署：通过Docker Compose一键启动FastAPI应用（8000端口）、PostgreSQL数据库、Redis缓存和Celery Worker四个服务；提供CPU版（Dockerfile）和GPU加速版（Dockerfile.gpu）两套镜像。")

# ── 3.2 非功能需求分析 ────────────────────────────────────────────────
add_heading2("3.2 非功能需求分析")

add_heading3("3.2.1 性能需求")
add_list_item("（1）视频处理：1分钟标准视频（GPU环境）端到端处理时间应在30秒以内；系统支持至少10个视频并发处理（performance.max_concurrent_videos=10）。")
add_list_item("（2）向量检索：在当前规模（千级向量）下，FAISS IndexFlatIP检索延迟应低于10 ms；数据规模扩展至百万级时可切换至HNSW（M=32，efSearch=16）或IVF（nlist=100，nprobe=10）索引，检索延迟保持在100 ms以内。")
add_list_item("（3）问答响应：端到端问答响应时间P95≤5秒；Redis缓存命中时响应时间≤2秒；系统支持至少100个并发问答请求（performance.max_concurrent_qa=100，uvicorn多worker模式）。")
add_list_item("（4）LLM调用：答案生成超时阈值30秒（qa.answer_timeout_seconds=30）；失败时最多重试3次（指数退避，初始等待1秒，倍增系数2，上限10秒，含随机抖动）。")
add_list_item("（5）缓存效率：系统运行期间缓存命中率目标≥30%（cache.target_hit_rate=0.3）；缓存容量上限1 024 MB，答案缓存TTL为3 600秒。")

add_heading3("3.2.2 可靠性需求")
add_list_item("（1）向量数据库连接失败时至多重试3次（指数退避）；持续不可用时返回HTTP 503响应。")
add_list_item("（2）视频处理失败时状态置为FAILED并记录详细错误信息，不影响其他视频的独立处理流程。")
add_list_item("（3）LLM API持续失败时提供基于字幕检索的降级答案，保证服务不因第三方接口中断而完全失效。")
add_list_item("（4）单次视频处理最多提取1 000帧（max_frames_per_video=1 000），防止超大视频导致内存溢出（OOM）。")

add_heading3("3.2.3 安全需求")
add_list_item("（1）传输安全：支持TLS 1.3加密传输；TrustedHostMiddleware防止Host头注入攻击。")
add_list_item("（2）数据安全：用户数据按需支持完整删除（级联清除视频文件、数据库记录、向量索引及缓存）；敏感配置（数据库密码、API密钥、SECRET_KEY）通过环境变量注入，不硬编码至代码库。")
add_list_item("（3）输入安全：对上传文件进行格式与MIME类型双重校验；对问题文本使用正则表达式过滤SQL注入、XSS和提示词注入攻击，拦截后记录安全事件日志。")

add_heading3("3.2.4 可扩展性需求")
add_list_item("（1）FastAPI应用和Celery Worker均采用无状态设计，可通过增加实例数量横向扩展；向量数据库预留分片支持。")
add_list_item("（2）特征提取模型通过config.yaml配置（models.clip.model_name、models.whisper.model_name、models.sentence_bert.model_name），支持替换为其他兼容变体，无需修改核心代码。")
add_list_item("（3）LLM服务通过工厂函数create_llm_service统一管理（参数llm_service_type），支持在GLM-4V、Gemini等服务间灵活切换。")

add_heading3("3.2.5 可维护性需求")
add_list_item("（1）代码按模块划分（video_preprocessor、feature_extractor、vector_db、qa_module、llm_service等），各模块职责单一，通过依赖注入解耦，便于独立替换和单元测试。")
add_list_item("（2）基于FastAPI自动生成OpenAPI规范文档（/docs路由）；通过/metrics和/system/status端点提供系统可观测性；结构化JSON日志支持日志聚合平台接入。")
add_list_item("（3）提供70+单元测试（pytest），覆盖数据模型、预处理、特征提取、向量检索和问答处理等核心路径，测试覆盖率目标85%以上。")

# ── 3.3 系统总体架构 ──────────────────────────────────────────────────
add_heading2("3.3 系统总体架构")
add_normal("系统采用分层微服务架构，自上而下共分为五层：表示层、API网关层、业务逻辑层、中间件层与数据持久化层，整体架构如图3-1所示。")

add_heading3("（1）表示层（Presentation Layer）")
add_normal("单页Web应用（SPA），以HTML/CSS/JavaScript实现，部署于web/index.html，由FastAPI的静态文件路由直接提供服务。前端通过HTTP REST API与后端通信；通过WebSocket端点（/ws/videos/{video_id}/status）接收视频处理进度实时推送；支持明暗主题切换、多轮对话（保留最近5轮上下文）及时间段选段问答功能。")

add_heading3("（2）API网关层（API Gateway Layer）")
add_normal("基于FastAPI框架构建RESTful服务，监听0.0.0.0:8000端口，uvicorn作为ASGI服务器（调试模式单Worker，生产模式最多8个Worker）。该层集成以下中间件：CORSMiddleware（跨域资源共享，允许来源可通过配置指定）、TrustedHostMiddleware（可信主机校验）、RateLimiterMiddleware（速率限制：60次/分钟、1 000次/小时）和MetricsMiddleware（Prometheus指标采集）。路由划分为三个模块：/api/videos（视频管理）、/api/qa（问答处理）和/api/auth（身份认证）。系统级端点包括/health（健康检查）、/metrics（Prometheus指标导出）和/system/status（系统资源与告警状态）。")

add_heading3("（3）业务逻辑层（Business Logic Layer）")
add_normal("包含系统四个核心处理模块：")
add_list_item("• VideoPreprocessor（视频预处理模块）：调用FFmpeg（ffmpeg-python库）和OpenCV，依次执行视频解码与元数据提取、自适应帧率关键帧提取、音频轨道PCM化与2秒分段切割，以及SRT/VTT格式字幕解析。")
add_list_item("• FeatureExtractor（多模态特征提取模块）：按需加载CLIP、Whisper、Sentence-BERT三个预训练模型（cuda优先，cpu回退），分别提取视觉（512维）、音频（512维）和文本（384维）特征，并通过2秒时间窗口融合算法生成多模态向量。")
add_list_item("• QuestionAnsweringModule（问答处理模块）：负责问题验证（安全过滤）、CLIP文本编码（512维）、FAISS全量检索并按video_id过滤、关键帧实时提取（FFmpeg优先），以及结构化提示词构建与GLM-4V-Flash答案生成的全流程编排；集成Redis缓存读写逻辑。")
add_list_item("• ResilientLLMService（弹性LLM服务）：封装底层LLM客户端（GLM-4V-Flash），提供指数退避重试（最多3次）、30秒超时控制与基于字幕的服务降级策略。")

add_heading3("（4）中间件层（Middleware Layer）")
add_list_item("• Celery异步任务队列（以Redis为Broker和Result Backend）：将耗时的视频处理任务（预处理+特征提取）从HTTP请求中解耦，由独立Worker进程异步执行；Worker数量可水平扩展。")
add_list_item("• Redis缓存：以(video_id, question_hash)为键缓存问答结果（TTL=3 600 s），加速重复问题的响应（命中时延<2 s）；同时作为Celery消息Broker和Result Backend。")

add_heading3("（5）数据持久化层（Data Persistence Layer）")
add_list_item("• PostgreSQL关系数据库：持久化Video元数据记录，通过SQLAlchemy ORM映射和Alembic迁移工具管理Schema；连接池配置pool_size=10，max_overflow=20。")
add_list_item("• FAISS向量索引：以IndexFlatIP实现精确余弦相似度检索（对L2归一化向量，内积等价于余弦相似度）；索引文件（data/vector_index.index）和元数据映射表（data/vector_index.metadata）以Pickle格式持久化至磁盘。")
add_list_item("• 视频文件存储：原始视频文件以UUID为文件名存储于data/videos/目录；临时处理文件（提取的音频、字幕等）存储于data/temp/目录，处理完成后清理。")

add_normal("两条主要处理流程如下：")
add_normal("视频处理流程：用户上传视频 → API网关校验格式与大小 → 保存至data/videos/ → 创建数据库记录（UPLOADING）→ 触发Celery异步任务 → Worker更新状态为PROCESSING → 视频预处理（解码、自适应抽帧、音频提取、字幕解析）→ 三模态特征提取（CLIP/Whisper/SBERT）→ 时间窗口融合 → 写入FAISS索引并持久化 → 数据库状态更新为READY → WebSocket推送完成通知。")
add_normal("问答处理流程：用户提交问题 → JWT认证 → 输入安全校验 → 检查Redis缓存（命中则直接返回）→ CLIP文本编码（512维）→ FAISS全量检索并按video_id过滤 → 取Top-5相关片段 → FFmpeg/OpenCV实时抽取关键帧 → 构建结构化提示词 → 调用GLM-4V-Flash（含重试与降级）→ 写入Redis缓存 → 返回答案文本、置信度与相关片段。")

# ── 3.4 数据模型设计 ──────────────────────────────────────────────────
add_heading2("3.4 数据模型设计")

add_heading3("3.4.1 关系数据库模型")
add_normal("Video模型存储于PostgreSQL数据库，通过SQLAlchemy ORM进行对象关系映射，各字段设计如表3-1所示。")
add_blank()
add_table_caption("表3-1  Video数据模型")

# 插入表格
tbl = doc.add_table(rows=1, cols=3)
tbl.style = 'Table Grid'
hdr = tbl.rows[0].cells
hdr[0].text = "字段名"
hdr[1].text = "类型"
hdr[2].text = "说明"
table_data = [
    ("id",           "UUID",           "主键，上传时自动生成，全局唯一"),
    ("filename",     "VARCHAR(255)",   "用户原始上传文件名"),
    ("storage_path", "VARCHAR(500)",   "服务器本地存储路径"),
    ("status",       "ENUM",           "UPLOADING / PROCESSING / READY / FAILED"),
    ("duration",     "FLOAT",          "视频总时长（秒）"),
    ("width",        "INTEGER",        "视频宽度（像素）"),
    ("height",       "INTEGER",        "视频高度（像素）"),
    ("format",       "VARCHAR(50)",    "视频编码格式（codec，如h264）"),
    ("fps",          "FLOAT",          "视频帧率"),
    ("has_audio",    "BOOLEAN",        "是否包含音频轨道"),
    ("video_metadata","JSONB",         "扩展元数据（比特率、字幕信息等）"),
    ("summary",      "TEXT",           "视频内容摘要（可选，LLM生成）"),
    ("suggested_questions","JSONB",    "系统推荐问题列表（可选）"),
    ("error_message","TEXT",           "处理失败时的详细错误信息"),
    ("upload_time",  "TIMESTAMP",      "上传时间（UTC）"),
    ("updated_at",   "TIMESTAMP",      "最后更新时间（UTC）"),
]
for row_data in table_data:
    row = tbl.add_row()
    for i, val in enumerate(row_data):
        row.cells[i].text = val
new_elements.append(tbl._element)

add_blank()
add_heading3("3.4.2 向量数据库模型")
add_normal("FAISS向量索引本身不存储结构化元数据，系统通过两张Python字典维护元数据映射，以Pickle格式持久化至磁盘：")
add_list_item("• metadata映射表：键为FAISS内部的整型索引ID，值为三元组（video_id: UUID, timestamp: float, feature_id: UUID），用于将检索结果回溯至具体视频和时间位置。")
add_list_item("• video_to_indices映射表：键为video_id（UUID），值为该视频所有向量对应的FAISS索引ID列表，支持快速查询和级联删除。")
add_normal("特征向量的逻辑结构如表3-2所示。")
add_blank()
add_table_caption("表3-2  FeatureVector逻辑模型")

tbl2 = doc.add_table(rows=1, cols=3)
tbl2.style = 'Table Grid'
hdr2 = tbl2.rows[0].cells
hdr2[0].text = "字段名"
hdr2[1].text = "类型"
hdr2[2].text = "说明"
tbl2_data = [
    ("id",        "UUID",           "特征向量唯一标识"),
    ("video_id",  "UUID",           "所属视频的UUID（外键关联Video表）"),
    ("timestamp", "FLOAT",          "对应视频时间戳（秒），即窗口中心时间"),
    ("embedding", "List[float]",    "归一化特征向量（512维，L2范数=1）"),
    ("modality",  "ENUM",           "VISUAL / AUDIO / TEXT / MULTIMODAL"),
    ("metadata",  "Dict",           "扩展字段（窗口边界、各模态权重等）"),
]
for row_data in tbl2_data:
    row = tbl2.add_row()
    for i, val in enumerate(row_data):
        row.cells[i].text = val
new_elements.append(tbl2._element)

add_blank()
add_heading3("3.4.3 视频状态转换机制")
add_normal("视频处理状态机定义四种状态及其转换条件：")
add_list_item("• UPLOADING → PROCESSING：Celery Worker接收到任务并调用decode_video()时，由update_status()触发状态变更为PROCESSING。")
add_list_item("• PROCESSING → READY：视频预处理和全部特征提取成功完成后，由Worker调用更新接口将状态置为READY，同时更新duration、width、height、format等元数据字段。")
add_list_item("• PROCESSING → FAILED：任意处理步骤发生不可恢复错误（VideoDecodingError或其他异常）时，状态置为FAILED，error_message字段记录详细错误原因。")
add_list_item("• FAILED为终态，不支持自动重试，需用户重新上传视频。")

# ── 3.5 核心算法设计 ──────────────────────────────────────────────────
add_heading2("3.5 核心算法设计")

add_heading3("3.5.1 多模态特征融合算法")
add_normal("给定视频的视觉特征集合V={vi}、音频特征集合A={aj}、文本特征集合T={tk}（其中vi∈ℝ512、aj∈ℝ512、tk∈ℝ384均为L2归一化向量），时间窗口大小Δ=2秒，融合算法执行以下六个步骤：")
add_list_item("步骤一（时间窗口划分）：将视频时间轴按Δ=2 s均等划分，第w个窗口覆盖区间Ww=[wΔ, (w+1)Δ)，共⌈D/Δ⌉个窗口（D为视频时长）。")
add_list_item("步骤二（窗口内特征收集）：Vw={vi|τi∈Ww}，Aw={aj|τj∈Ww}，Tw={tk|τk∈Ww}。")
add_list_item("步骤三（模态内均值聚合）：v̄w=（1/|Vw|）Σvi，āw=（1/|Aw|）Σaj，t̄w=（1/|Tw|）Σtk；子集为空时对应均值向量缺失，不参与融合。")
add_list_item("步骤四（零填充至统一维度）：将384维文本均值向量尾部补零至512维：t̄w_padded=[t̄w; 0^128]∈ℝ512。视觉与音频均值向量无需处理。")
add_list_item("步骤五（等权注意力加权融合）：设非空模态数为Nw（1≤Nw≤3），各可用模态权重ωm=1/Nw，缺失模态置零，确保Σωm=1；加权求和：fw_raw=（1/Nw）[1{|Vw|>0}·v̄w + 1{|Aw|>0}·āw + 1{|Tw|>0}·t̄w_padded]。")
add_list_item("步骤六（L2归一化）：fw=fw_raw/‖fw_raw‖₂∈ℝ512；归一化保证各窗口融合向量范数恒为1（误差<1e-5），使IndexFlatIP内积等价于余弦相似度。")
add_normal("算法正确性保证：权重之和恒等于1（误差<1e-6）；融合向量L2范数为1；融合向量数量等于时间窗口数量。所有窗口融合向量{fw}连同（video_id, 窗口中心时间戳）批量写入FAISS索引。")

add_heading3("3.5.2 跨模态向量检索算法")
add_normal("问答阶段使用CLIP文本编码器将用户问题编码至与视觉特征同一语义空间，再在FAISS索引中执行全量精确检索。算法步骤如下：")
add_list_item("步骤一（问题编码）：调用clip_model.get_text_features（输入文本截断至77 token），取输出张量经L2归一化得q∈ℝ512；与视觉特征提取使用同一CLIP模型（openai/clip-vit-base-patch32），保证跨模态语义空间一致。")
add_list_item("步骤二（全量索引搜索）：由于FAISS按全局相似度排序，目标视频向量可能散落于索引任意位置，简单Top-K截断将导致漏检。因此，当指定video_id时将搜索数量设为索引向量总数N_total，执行精确全量检索：(scores, indices) = faiss_index.search(q, N_total)，时间复杂度O(N_total·d)。")
add_list_item("步骤三（过滤与Top-K筛选）：遍历检索结果，仅保留video_id匹配的条目，相似度截断至[0,1]，按相似度降序取前K=5条（可配置，默认qa.top_k_segments=5）。")
add_list_item("步骤四（片段时间范围构建）：以命中时间戳τ为中心，前后各扩展context_window=2 s：start_time=max(0, τ-2.0)，end_time=min(D, τ+2.0)，确保时间范围在视频总时长D范围内。")
add_list_item("步骤五（关键帧提取与答案生成）：对各片段取中间时刻关键帧（优先FFmpeg管道，回退OpenCV），最多取3张图；将关键帧图像与结构化提示词（含问题文本及字幕上下文）联合提交至GLM-4V-Flash，生成自然语言答案。")
add_formula("Top-K = argmax_{S⊆D,|S|=K} Σ_{f_i∈S} q^T f_i，s.t. video_id(f_i) = target_id    式（3-1）")
add_normal("算法正确性保证：由式（2-13），对L2归一化向量，IndexFlatIP内积最大化等价于余弦相似度最大化；全量搜索策略保证对目标视频的召回率为100%（不遗漏任何相关片段）；相似度值确保在[0,1]范围内，作为置信度计算依据。")

# ══════════════════════════════════════════════════════════════════════
#  将所有新元素移动到 insert_before 节点之前
# ══════════════════════════════════════════════════════════════════════
# 此时 new_elements 里的节点已被 add_paragraph 等方法附加到 body 末尾
# 我们需要把它们移到 insert_before 前，并保持顺序

# 重新找到 insert_before（删除旧段落后已是第四章段落）
paras_final = body.findall(qn('w:p'))
# 找第四章
for p in paras_final:
    runs = p.findall('.//' + qn('w:t'))
    text = ''.join(r.text or '' for r in runs).strip()
    if '第四章' in text and len(text) > 3:
        insert_before = p
        break

for elem in new_elements:
    # 先从当前位置（末尾）移除，再插到 insert_before 之前
    if elem.getparent() is not None:
        elem.getparent().remove(elem)
    insert_before.addprevious(elem)

doc.save(OUTPUT_PATH)
print(f"已保存至：{OUTPUT_PATH}")
print("第三章修改完成！")
