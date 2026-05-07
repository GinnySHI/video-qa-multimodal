"""
输入验证工具
"""

from pathlib import Path
from typing import List


def validate_video_format(filename: str, supported_formats: List[str]) -> bool:
    """
    验证视频文件格式
    
    Args:
        filename: 文件名
        supported_formats: 支持的格式列表
        
    Returns:
        是否为支持的格式
    """
    file_ext = Path(filename).suffix.lower().lstrip('.')
    return file_ext in [fmt.lower() for fmt in supported_formats]


def validate_file_size(file_size_bytes: int, max_size_gb: int) -> bool:
    """
    验证文件大小
    
    Args:
        file_size_bytes: 文件大小（字节）
        max_size_gb: 最大允许大小（GB）
        
    Returns:
        是否在允许范围内
    """
    max_size_bytes = max_size_gb * 1024 * 1024 * 1024
    return file_size_bytes <= max_size_bytes
