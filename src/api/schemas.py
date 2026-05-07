"""
API请求和响应的Pydantic模型
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class VideoUploadResponse(BaseModel):
    """视频上传响应"""
    video_id: UUID = Field(..., description="视频唯一ID")
    filename: str = Field(..., description="文件名")
    status: str = Field(..., description="处理状态")
    upload_time: datetime = Field(..., description="上传时间")
    message: str = Field(default="视频上传成功", description="响应消息")
    
    class Config:
        from_attributes = True


class VideoStatusResponse(BaseModel):
    """视频状态响应"""
    video_id: UUID
    filename: str
    status: str
    duration: Optional[float] = None
    width: Optional[int] = None
    height: Optional[int] = None
    format: Optional[str] = None
    error_message: Optional[str] = None
    upload_time: datetime
    updated_at: datetime
    summary: Optional[str] = None
    suggested_questions: Optional[List[str]] = None

    class Config:
        from_attributes = True


class ErrorResponse(BaseModel):
    """错误响应"""
    error: str = Field(..., description="错误类型")
    message: str = Field(..., description="错误消息")
    details: Optional[Dict[str, Any]] = Field(default=None, description="详细信息")
