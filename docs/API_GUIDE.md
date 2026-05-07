# API使用指南

## 概述

多模态视频问答系统提供RESTful API，支持视频上传、处理和智能问答功能。

## 基础信息

- **Base URL**: `http://localhost:8000`
- **API版本**: v1
- **认证方式**: JWT Token (可选)
- **数据格式**: JSON
- **字符编码**: UTF-8

## 快速开始

### 1. 上传视频

```bash
curl -X POST "http://localhost:8000/api/videos/upload" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@video.mp4"
```

**响应示例:**
```json
{
  "video_id": "550e8400-e29b-41d4-a716-446655440000",
  "filename": "video.mp4",
  "status": "UPLOADING",
  "upload_time": "2024-01-01T12:00:00Z",
  "message": "视频上传成功，正在等待处理"
}
```

### 2. 查询视频状态

```bash
curl -X GET "http://localhost:8000/api/videos/550e8400-e29b-41d4-a716-446655440000"
```

**响应示例:**
```json
{
  "video_id": "550e8400-e29b-41d4-a716-446655440000",
  "filename": "video.mp4",
  "status": "READY",
  "duration": 60.5,
  "width": 1920,
  "height": 1080
}
```


### 3. 提交问题

```bash
curl -X POST "http://localhost:8000/api/qa/ask" \
  -H "Content-Type: application/json" \
  -d '{
    "video_id": "550e8400-e29b-41d4-a716-446655440000",
    "question": "视频中的主角在做什么？",
    "language": "zh"
  }'
```

**响应示例:**
```json
{
  "answer": "主角正在公园里跑步",
  "confidence": 0.85,
  "relevant_segments": [
    {
      "video_id": "550e8400-e29b-41d4-a716-446655440000",
      "start_time": 10.0,
      "end_time": 14.0,
      "transcript": "主角在公园里跑步",
      "relevance_score": 0.9
    }
  ],
  "reasoning": "Based on 2 relevant video segments.",
  "processing_time": 1.23
}
```

## API端点详解

### 视频管理 API

#### POST /api/videos/upload

上传视频文件到系统。

**请求参数:**
- `file` (multipart/form-data, required): 视频文件

**支持格式:**
- MP4 (.mp4)
- AVI (.avi)
- MOV (.mov)
- MKV (.mkv)

**文件限制:**
- 最大文件大小: 2GB
- MIME类型必须与文件扩展名匹配

**响应字段:**
- `video_id`: 视频唯一标识符
- `filename`: 原始文件名
- `status`: 处理状态 (UPLOADING/PROCESSING/READY/FAILED)
- `upload_time`: 上传时间戳
- `message`: 响应消息


#### GET /api/videos/{video_id}

查询视频处理状态和元数据。

**路径参数:**
- `video_id` (UUID, required): 视频ID

**响应字段:**
- `video_id`: 视频ID
- `filename`: 文件名
- `status`: 处理状态
- `duration`: 视频时长（秒）
- `width`: 视频宽度（像素）
- `height`: 视频高度（像素）
- `format`: 视频格式
- `error_message`: 错误信息（如果失败）
- `upload_time`: 上传时间
- `updated_at`: 最后更新时间

**状态说明:**
- `UPLOADING`: 正在上传
- `PROCESSING`: 正在处理
- `READY`: 处理完成，可以问答
- `FAILED`: 处理失败

#### DELETE /api/videos/{video_id}

删除视频及其所有相关数据。

**路径参数:**
- `video_id` (UUID, required): 视频ID

**响应:**
- HTTP 204 No Content (成功)
- HTTP 404 Not Found (视频不存在)

**注意事项:**
- 删除操作不可逆
- 会同时删除视频文件、特征向量和缓存数据

### 问答 API

#### POST /api/qa/ask

基于视频内容回答用户问题。

**请求体:**
```json
{
  "video_id": "UUID",
  "question": "string (10-500字符)",
  "language": "zh|en"
}
```

**请求字段:**
- `video_id` (UUID, required): 视频ID
- `question` (string, required): 问题文本，长度10-500字符
- `language` (string, optional): 语言代码，默认"zh"


**响应字段:**
- `answer` (string): 答案文本
- `confidence` (float): 置信度分数 (0-1)
- `relevant_segments` (array): 相关视频片段列表
  - `video_id`: 视频ID
  - `start_time`: 片段开始时间（秒）
  - `end_time`: 片段结束时间（秒）
  - `transcript`: 字幕文本
  - `relevance_score`: 相关度分数 (0-1)
- `reasoning` (string): 推理过程说明
- `processing_time` (float): 处理时间（秒）

**性能指标:**
- P95延迟: < 5秒
- 并发支持: 100+ 请求

#### GET /api/qa/health

检查问答服务健康状态。

**响应示例:**
```json
{
  "status": "healthy",
  "service": "qa",
  "vector_db_stats": {
    "total_vectors": 10000,
    "dimension": 768
  },
  "cache_metrics": {
    "hit_rate": 0.35,
    "total_requests": 1000,
    "cache_hits": 350
  }
}
```

### 系统监控 API

#### GET /

API根端点，返回基本信息。

#### GET /health

健康检查端点，用于负载均衡器。

#### GET /metrics

Prometheus指标端点，导出系统性能指标。

#### GET /system/status

系统状态端点，返回资源使用情况和告警。


## 错误处理

### 错误响应格式

所有错误响应遵循统一格式：

```json
{
  "error": "ERROR_CODE",
  "message": "人类可读的错误消息",
  "details": {
    "additional": "context"
  }
}
```

### 错误码列表

| 错误码 | HTTP状态码 | 说明 | 解决方案 |
|--------|-----------|------|---------|
| UNSUPPORTED_FORMAT | 400 | 不支持的视频格式 | 使用MP4/AVI/MOV/MKV格式 |
| INVALID_MIME_TYPE | 400 | MIME类型不匹配 | 确保文件扩展名正确 |
| FILE_TOO_LARGE | 400 | 文件超过2GB | 压缩或分割视频 |
| FILE_SAVE_ERROR | 500 | 文件保存失败 | 检查磁盘空间 |
| INVALID_QUESTION | 400 | 问题格式无效 | 问题长度10-500字符 |
| VIDEO_NOT_FOUND | 404 | 视频不存在 | 检查video_id是否正确 |
| VIDEO_NOT_READY | 400 | 视频未处理完成 | 等待处理完成后重试 |
| SERVICE_ERROR | 503 | 服务暂时不可用 | 稍后重试 |
| RATE_LIMIT_EXCEEDED | 429 | 请求频率超限 | 降低请求频率 |

### 错误示例

**视频格式不支持:**
```json
{
  "error": "UNSUPPORTED_FORMAT",
  "message": "不支持的视频格式，请上传MP4、AVI、MOV或MKV格式",
  "details": {
    "filename": "video.wmv",
    "supported_formats": ["mp4", "avi", "mov", "mkv"]
  }
}
```

**文件过大:**
```json
{
  "error": "FILE_TOO_LARGE",
  "message": "视频文件大小超过2GB，请上传较小的文件",
  "details": {
    "max_size_mb": 2048,
    "actual_size_mb": 2560.5
  }
}
```

**视频不存在:**
```json
{
  "error": "VIDEO_NOT_FOUND",
  "message": "视频ID 550e8400-e29b-41d4-a716-446655440000 不存在",
  "details": {
    "video_id": "550e8400-e29b-41d4-a716-446655440000"
  }
}
```


## 速率限制

为保护系统稳定性，API实施以下速率限制：

- **每分钟**: 60 请求
- **每小时**: 1000 请求

超过限制时返回 HTTP 429 错误。

**响应头:**
```
X-RateLimit-Limit: 60
X-RateLimit-Remaining: 45
X-RateLimit-Reset: 1640000000
```

## 最佳实践

### 1. 轮询视频状态

上传视频后，使用指数退避策略轮询状态：

```python
import time
import requests

def wait_for_video_ready(video_id, max_wait=300):
    """等待视频处理完成"""
    wait_time = 1
    elapsed = 0
    
    while elapsed < max_wait:
        response = requests.get(f"http://localhost:8000/api/videos/{video_id}")
        data = response.json()
        
        if data["status"] == "READY":
            return True
        elif data["status"] == "FAILED":
            raise Exception(f"Video processing failed: {data.get('error_message')}")
        
        time.sleep(wait_time)
        elapsed += wait_time
        wait_time = min(wait_time * 2, 30)  # 指数退避，最大30秒
    
    raise TimeoutError("Video processing timeout")
```

### 2. 错误重试

对于临时错误（503），使用重试机制：

```python
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.util.retry import Retry

def create_session_with_retry():
    """创建带重试的会话"""
    session = requests.Session()
    
    retry = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=[500, 502, 503, 504],
        allowed_methods=["GET", "POST"]
    )
    
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    
    return session
```


### 3. 批量处理

处理多个视频时，使用并发请求：

```python
import asyncio
import aiohttp

async def upload_videos(video_files):
    """并发上传多个视频"""
    async with aiohttp.ClientSession() as session:
        tasks = []
        for video_file in video_files:
            task = upload_single_video(session, video_file)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return results

async def upload_single_video(session, video_file):
    """上传单个视频"""
    url = "http://localhost:8000/api/videos/upload"
    
    with open(video_file, "rb") as f:
        data = aiohttp.FormData()
        data.add_field("file", f, filename=video_file)
        
        async with session.post(url, data=data) as response:
            return await response.json()
```

### 4. 缓存优化

相同问题会被缓存，重复查询可获得更快响应：

```python
def ask_question_with_cache(video_id, question):
    """提交问题（利用缓存）"""
    response = requests.post(
        "http://localhost:8000/api/qa/ask",
        json={
            "video_id": video_id,
            "question": question,
            "language": "zh"
        }
    )
    
    data = response.json()
    
    # 检查处理时间，缓存命中通常 < 100ms
    if data["processing_time"] < 0.1:
        print("Cache hit!")
    
    return data
```

## 性能优化建议

### 视频上传优化

1. **压缩视频**: 使用H.264编码，降低比特率
2. **分段上传**: 大文件使用分段上传（未来支持）
3. **并发限制**: 同时上传不超过10个视频

### 问答性能优化

1. **问题缓存**: 相同问题会被缓存，缓存命中率 > 30%
2. **批量查询**: 使用异步请求并发提交多个问题
3. **超时设置**: 设置合理的超时时间（建议10秒）


## SDK示例

### Python SDK

```python
import requests
from typing import Optional, Dict, Any

class VideoQAClient:
    """多模态视频问答系统客户端"""
    
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.session = requests.Session()
    
    def upload_video(self, video_path: str) -> Dict[str, Any]:
        """上传视频"""
        url = f"{self.base_url}/api/videos/upload"
        
        with open(video_path, "rb") as f:
            files = {"file": f}
            response = self.session.post(url, files=files)
            response.raise_for_status()
            return response.json()
    
    def get_video_status(self, video_id: str) -> Dict[str, Any]:
        """查询视频状态"""
        url = f"{self.base_url}/api/videos/{video_id}"
        response = self.session.get(url)
        response.raise_for_status()
        return response.json()
    
    def ask_question(
        self,
        video_id: str,
        question: str,
        language: str = "zh"
    ) -> Dict[str, Any]:
        """提交问题"""
        url = f"{self.base_url}/api/qa/ask"
        
        payload = {
            "video_id": video_id,
            "question": question,
            "language": language
        }
        
        response = self.session.post(url, json=payload)
        response.raise_for_status()
        return response.json()
    
    def delete_video(self, video_id: str) -> None:
        """删除视频"""
        url = f"{self.base_url}/api/videos/{video_id}"
        response = self.session.delete(url)
        response.raise_for_status()

# 使用示例
client = VideoQAClient()

# 上传视频
result = client.upload_video("video.mp4")
video_id = result["video_id"]

# 等待处理完成
import time
while True:
    status = client.get_video_status(video_id)
    if status["status"] == "READY":
        break
    time.sleep(2)

# 提问
answer = client.ask_question(video_id, "视频中的主角在做什么？")
print(f"答案: {answer['answer']}")
print(f"置信度: {answer['confidence']}")
```


### JavaScript SDK

```javascript
class VideoQAClient {
  constructor(baseUrl = 'http://localhost:8000') {
    this.baseUrl = baseUrl;
  }

  async uploadVideo(file) {
    const formData = new FormData();
    formData.append('file', file);

    const response = await fetch(`${this.baseUrl}/api/videos/upload`, {
      method: 'POST',
      body: formData
    });

    if (!response.ok) {
      throw new Error(`Upload failed: ${response.statusText}`);
    }

    return await response.json();
  }

  async getVideoStatus(videoId) {
    const response = await fetch(`${this.baseUrl}/api/videos/${videoId}`);

    if (!response.ok) {
      throw new Error(`Get status failed: ${response.statusText}`);
    }

    return await response.json();
  }

  async askQuestion(videoId, question, language = 'zh') {
    const response = await fetch(`${this.baseUrl}/api/qa/ask`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        video_id: videoId,
        question: question,
        language: language
      })
    });

    if (!response.ok) {
      throw new Error(`Ask question failed: ${response.statusText}`);
    }

    return await response.json();
  }

  async deleteVideo(videoId) {
    const response = await fetch(`${this.baseUrl}/api/videos/${videoId}`, {
      method: 'DELETE'
    });

    if (!response.ok) {
      throw new Error(`Delete failed: ${response.statusText}`);
    }
  }
}

// 使用示例
const client = new VideoQAClient();

// 上传视频
const fileInput = document.querySelector('input[type="file"]');
const result = await client.uploadVideo(fileInput.files[0]);
const videoId = result.video_id;

// 等待处理完成
while (true) {
  const status = await client.getVideoStatus(videoId);
  if (status.status === 'READY') break;
  await new Promise(resolve => setTimeout(resolve, 2000));
}

// 提问
const answer = await client.askQuestion(videoId, '视频中的主角在做什么？');
console.log(`答案: ${answer.answer}`);
console.log(`置信度: ${answer.confidence}`);
```

## 常见问题

### Q: 支持哪些视频格式？
A: 支持MP4、AVI、MOV、MKV格式，推荐使用H.264编码的MP4格式。

### Q: 视频处理需要多长时间？
A: 使用GPU时，1分钟视频约需30秒处理。实际时间取决于视频分辨率和系统负载。

### Q: 如何提高问答准确率？
A: 
1. 确保视频包含清晰的音频或字幕
2. 问题表述清晰具体
3. 避免过于抽象的问题

### Q: 缓存如何工作？
A: 相同视频的相同问题会被缓存1小时，缓存命中时响应时间 < 100ms。

### Q: 如何处理大视频文件？
A: 当前限制2GB，建议压缩视频或分割成多个片段分别上传。

## 技术支持

- **文档**: https://docs.example.com
- **GitHub**: https://github.com/example/video-qa
- **问题反馈**: https://github.com/example/video-qa/issues

## 更新日志

### v1.0.0 (2024-01-01)
- 初始版本发布
- 支持视频上传和问答
- 实现缓存机制
- 添加监控和告警
