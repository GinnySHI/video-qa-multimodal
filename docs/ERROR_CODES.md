# API错误码文档

## 概述

本文档详细说明多模态视频问答系统API的所有错误码、错误消息和解决方案。

## 错误响应格式

所有API错误响应遵循统一的JSON格式：

```json
{
  "error": "ERROR_CODE",
  "message": "人类可读的错误消息",
  "details": {
    "key": "value"
  }
}
```

## 视频上传错误 (4xx)

### UNSUPPORTED_FORMAT

**HTTP状态码**: 400 Bad Request

**说明**: 上传的视频格式不在支持列表中

**错误消息**: "不支持的视频格式，请上传MP4、AVI、MOV或MKV格式"

**示例响应**:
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

**解决方案**:
1. 使用FFmpeg转换视频格式: `ffmpeg -i input.wmv -c:v libx264 output.mp4`
2. 确保文件扩展名正确
3. 使用支持的格式重新上传

**相关需求**: 需求 1.1, 1.3

---

### INVALID_MIME_TYPE

**HTTP状态码**: 400 Bad Request

**说明**: 文件的MIME类型与文件扩展名不匹配

**错误消息**: "文件MIME类型与扩展名不匹配"

**示例响应**:
```json
{
  "error": "INVALID_MIME_TYPE",
  "message": "文件MIME类型与扩展名不匹配",
  "details": {
    "filename": "video.mp4",
    "content_type": "video/x-msvideo",
    "expected_mime_types": ["video/mp4", "application/mp4"]
  }
}
```

**解决方案**:
1. 检查文件是否被错误重命名
2. 使用正确的文件扩展名
3. 重新导出视频文件

**相关需求**: 需求 16.1


---

### FILE_TOO_LARGE

**HTTP状态码**: 400 Bad Request

**说明**: 上传的文件大小超过2GB限制

**错误消息**: "视频文件大小超过2GB，请上传较小的文件"

**示例响应**:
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

**解决方案**:
1. 压缩视频: `ffmpeg -i input.mp4 -crf 28 output.mp4`
2. 降低分辨率: `ffmpeg -i input.mp4 -vf scale=1280:720 output.mp4`
3. 分割视频为多个片段
4. 降低比特率: `ffmpeg -i input.mp4 -b:v 2M output.mp4`

**相关需求**: 需求 1.2, 12.4

---

### FILE_SAVE_ERROR

**HTTP状态码**: 500 Internal Server Error

**说明**: 服务器保存视频文件时发生错误

**错误消息**: "保存视频文件失败"

**示例响应**:
```json
{
  "error": "FILE_SAVE_ERROR",
  "message": "保存视频文件失败",
  "details": {
    "reason": "Disk quota exceeded"
  }
}
```

**解决方案**:
1. 检查服务器磁盘空间
2. 检查文件系统权限
3. 稍后重试
4. 联系系统管理员

**相关需求**: 需求 13.1

---

## 视频查询错误 (4xx)

### VIDEO_NOT_FOUND

**HTTP状态码**: 404 Not Found

**说明**: 指定的视频ID不存在

**错误消息**: "视频ID {video_id} 不存在"

**示例响应**:
```json
{
  "error": "VIDEO_NOT_FOUND",
  "message": "视频ID 550e8400-e29b-41d4-a716-446655440000 不存在",
  "details": {
    "video_id": "550e8400-e29b-41d4-a716-446655440000"
  }
}
```

**解决方案**:
1. 检查video_id是否正确
2. 确认视频未被删除
3. 重新上传视频

**相关需求**: 需求 18.4


---

## 问答错误 (4xx)

### INVALID_QUESTION

**HTTP状态码**: 400 Bad Request

**说明**: 问题格式无效（长度不符合要求或包含恶意内容）

**错误消息**: 具体错误原因（如"问题长度必须在10-500字符之间"）

**示例响应**:
```json
{
  "error": "INVALID_QUESTION",
  "message": "问题长度必须在10-500字符之间",
  "details": {
    "question": "什么？",
    "length": 3,
    "min_length": 10,
    "max_length": 500
  }
}
```

**解决方案**:
1. 确保问题长度在10-500字符之间
2. 避免使用特殊字符和恶意内容
3. 使用清晰具体的问题表述

**相关需求**: 需求 7.1, 7.2, 7.5

---

### VIDEO_NOT_READY

**HTTP状态码**: 400 Bad Request

**说明**: 视频尚未处理完成，无法进行问答

**错误消息**: "视频尚未处理完成，当前状态: {status}"

**示例响应**:
```json
{
  "error": "VIDEO_NOT_READY",
  "message": "视频尚未处理完成，当前状态: PROCESSING",
  "details": {
    "video_id": "550e8400-e29b-41d4-a716-446655440000",
    "current_status": "PROCESSING"
  }
}
```

**解决方案**:
1. 等待视频处理完成（状态变为READY）
2. 使用GET /api/videos/{video_id}轮询状态
3. 如果状态为FAILED，检查error_message

**相关需求**: 需求 2.7, 18.5

---

## 服务错误 (5xx)

### SERVICE_ERROR

**HTTP状态码**: 503 Service Unavailable

**说明**: 服务暂时不可用（向量数据库、LLM服务等）

**错误消息**: "问答服务暂时不可用，请稍后重试"

**示例响应**:
```json
{
  "error": "SERVICE_ERROR",
  "message": "问答服务暂时不可用，请稍后重试",
  "details": {
    "reason": "Vector database connection timeout"
  }
}
```

**解决方案**:
1. 使用指数退避重试（最多3次）
2. 检查服务状态: GET /system/status
3. 等待服务恢复
4. 联系技术支持

**相关需求**: 需求 14.2, 14.3


---

### INTERNAL_ERROR

**HTTP状态码**: 500 Internal Server Error

**说明**: 服务器内部错误

**错误消息**: "视频上传过程中发生错误" 或其他具体错误

**示例响应**:
```json
{
  "error": "INTERNAL_ERROR",
  "message": "视频上传过程中发生错误",
  "details": {
    "reason": "Unexpected error occurred"
  }
}
```

**解决方案**:
1. 重试操作
2. 检查请求参数是否正确
3. 查看系统日志
4. 联系技术支持

**相关需求**: 需求 14.6

---

## 速率限制错误 (4xx)

### RATE_LIMIT_EXCEEDED

**HTTP状态码**: 429 Too Many Requests

**说明**: 请求频率超过限制

**错误消息**: "请求频率超限，请稍后重试"

**响应头**:
```
X-RateLimit-Limit: 60
X-RateLimit-Remaining: 0
X-RateLimit-Reset: 1640000000
Retry-After: 30
```

**示例响应**:
```json
{
  "error": "RATE_LIMIT_EXCEEDED",
  "message": "请求频率超限，请稍后重试",
  "details": {
    "limit": 60,
    "window": "1 minute",
    "retry_after": 30
  }
}
```

**解决方案**:
1. 降低请求频率
2. 使用Retry-After头中的时间等待
3. 实现客户端速率限制
4. 考虑批量处理请求

**相关需求**: 需求 16.5

---

## 错误处理最佳实践

### 1. 重试策略

```python
import time
import requests
from requests.exceptions import RequestException

def retry_with_backoff(func, max_retries=3, base_delay=1):
    """使用指数退避的重试策略"""
    for attempt in range(max_retries):
        try:
            return func()
        except RequestException as e:
            if attempt == max_retries - 1:
                raise
            
            # 检查是否应该重试
            if hasattr(e, 'response') and e.response is not None:
                status_code = e.response.status_code
                # 只重试5xx错误和429
                if status_code not in [429, 500, 502, 503, 504]:
                    raise
            
            # 指数退避
            delay = base_delay * (2 ** attempt)
            time.sleep(delay)
```

### 2. 错误日志记录

```python
import logging

logger = logging.getLogger(__name__)

def handle_api_error(response):
    """处理API错误响应"""
    try:
        error_data = response.json()
        error_code = error_data.get('error', 'UNKNOWN')
        message = error_data.get('message', 'Unknown error')
        details = error_data.get('details', {})
        
        logger.error(
            f"API Error: {error_code} - {message}",
            extra={
                'error_code': error_code,
                'status_code': response.status_code,
                'details': details
            }
        )
        
        return error_code, message, details
    except Exception:
        logger.error(f"Failed to parse error response: {response.text}")
        return 'PARSE_ERROR', response.text, {}
```

### 3. 用户友好的错误消息

```python
ERROR_MESSAGES = {
    'UNSUPPORTED_FORMAT': '视频格式不支持，请使用MP4、AVI、MOV或MKV格式',
    'FILE_TOO_LARGE': '文件太大，请上传小于2GB的视频',
    'VIDEO_NOT_FOUND': '找不到该视频，请检查视频ID',
    'VIDEO_NOT_READY': '视频正在处理中，请稍后再试',
    'INVALID_QUESTION': '问题格式不正确，请输入10-500字符的问题',
    'SERVICE_ERROR': '服务暂时不可用，请稍后重试',
    'RATE_LIMIT_EXCEEDED': '请求太频繁，请稍后再试',
}

def get_user_friendly_message(error_code):
    """获取用户友好的错误消息"""
    return ERROR_MESSAGES.get(error_code, '发生未知错误，请联系技术支持')
```

## 监控和告警

### 错误率监控

系统监控以下错误指标：

- **4xx错误率**: 客户端错误比例
- **5xx错误率**: 服务器错误比例
- **特定错误码频率**: 各错误码出现次数

### 告警阈值

- 5xx错误率 > 1%: 触发告警
- VIDEO_NOT_FOUND错误率 > 5%: 可能的数据一致性问题
- RATE_LIMIT_EXCEEDED频繁触发: 可能的恶意请求

## 相关文档

- [API使用指南](API_GUIDE.md)
- [系统监控文档](MONITORING.md)
- [故障排查指南](TROUBLESHOOTING.md)
