"""
日志配置模块 - Task 13.2
配置结构化日志和错误跟踪 (需求 17.4)
"""

import logging
import sys
from pathlib import Path
from typing import Optional

from pythonjsonlogger import jsonlogger


class CustomJsonFormatter(jsonlogger.JsonFormatter):
    """
    自定义JSON日志格式化器
    添加额外的上下文信息
    """
    
    def add_fields(self, log_record, record, message_dict):
        """添加自定义字段"""
        super().add_fields(log_record, record, message_dict)
        
        # 添加时间戳
        if not log_record.get('timestamp'):
            log_record['timestamp'] = record.created
        
        # 添加日志级别
        if log_record.get('level'):
            log_record['level'] = record.levelname
        else:
            log_record['level'] = record.levelname
        
        # 添加模块信息
        log_record['module'] = record.module
        log_record['function'] = record.funcName
        log_record['line'] = record.lineno


def setup_logging(
    log_level: str = "INFO",
    log_file: Optional[str] = None,
    json_format: bool = True
) -> None:
    """
    配置应用日志
    
    Args:
        log_level: 日志级别（DEBUG/INFO/WARNING/ERROR/CRITICAL）
        log_file: 日志文件路径。如果为None，只输出到控制台
        json_format: 是否使用JSON格式
    """
    # 创建日志目录
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
    
    # 配置根logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper()))
    
    # 清除现有handlers
    root_logger.handlers.clear()
    
    # 创建格式化器
    if json_format:
        formatter = CustomJsonFormatter(
            '%(timestamp)s %(level)s %(name)s %(module)s %(funcName)s %(lineno)d %(message)s'
        )
    else:
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(module)s:%(funcName)s:%(lineno)d - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
    
    # 控制台handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, log_level.upper()))
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # 文件handler
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(getattr(logging, log_level.upper()))
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
    
    # 配置第三方库的日志级别
    logging.getLogger("uvicorn").setLevel(logging.INFO)
    logging.getLogger("fastapi").setLevel(logging.INFO)
    logging.getLogger("sqlalchemy").setLevel(logging.WARNING)
    
    logging.info(f"Logging configured: level={log_level}, file={log_file}, json={json_format}")


def get_logger(name: str) -> logging.Logger:
    """
    获取logger实例
    
    Args:
        name: logger名称（通常使用__name__）
        
    Returns:
        Logger实例
    """
    return logging.getLogger(name)


class ErrorTracker:
    """
    错误跟踪器
    记录详细的错误堆栈和上下文信息
    """
    
    def __init__(self, logger: logging.Logger):
        """
        初始化错误跟踪器
        
        Args:
            logger: Logger实例
        """
        self.logger = logger
    
    def track_error(
        self,
        error: Exception,
        context: Optional[dict] = None,
        level: str = "ERROR"
    ) -> None:
        """
        跟踪错误
        
        Args:
            error: 异常对象
            context: 上下文信息
            level: 日志级别
        """
        error_info = {
            "error_type": type(error).__name__,
            "error_message": str(error),
            "context": context or {}
        }
        
        log_method = getattr(self.logger, level.lower())
        log_method(
            f"Error occurred: {error_info['error_type']}",
            extra=error_info,
            exc_info=True
        )
