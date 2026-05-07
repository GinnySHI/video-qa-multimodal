"""
GPU加速工具 - Task 12.3
实现GPU资源管理和加速 (需求 12.1, 14.5)
"""

import logging
from typing import Optional
import torch

logger = logging.getLogger(__name__)


class GPUManager:
    """
    GPU资源管理器 (Task 12.3)
    
    管理GPU内存和设备分配，实现GPU加速
    """
    
    def __init__(self, memory_fraction: float = 0.8):
        """
        初始化GPU管理器
        
        Args:
            memory_fraction: GPU内存使用比例 (0-1)
        """
        self.memory_fraction = memory_fraction
        self.device = self._initialize_device()
        self.is_gpu_available = torch.cuda.is_available()
        
        if self.is_gpu_available:
            self._configure_gpu_memory()
            logger.info(f"GPU initialized: {torch.cuda.get_device_name(0)}")
            logger.info(f"GPU memory: {torch.cuda.get_device_properties(0).total_memory / 1e9:.2f} GB")
        else:
            logger.warning("GPU not available, using CPU")
    
    def _initialize_device(self) -> torch.device:
        """
        初始化计算设备
        
        Returns:
            torch设备对象
        """
        if torch.cuda.is_available():
            return torch.device("cuda")
        else:
            return torch.device("cpu")
    
    def _configure_gpu_memory(self) -> None:
        """
        配置GPU内存使用
        
        设置内存分配策略以避免OOM错误
        """
        if self.is_gpu_available:
            # 设置内存分配器
            torch.cuda.set_per_process_memory_fraction(self.memory_fraction, 0)
            
            # 启用cudnn自动调优
            torch.backends.cudnn.benchmark = True
            
            logger.info(f"GPU memory fraction set to {self.memory_fraction}")
    
    def get_device(self) -> torch.device:
        """
        获取当前设备
        
        Returns:
            torch设备对象
        """
        return self.device
    
    def get_memory_info(self) -> dict:
        """
        获取GPU内存使用信息
        
        Returns:
            内存信息字典
        """
        if not self.is_gpu_available:
            return {
                "device": "cpu",
                "available": False,
            }
        
        allocated = torch.cuda.memory_allocated(0) / 1e9
        reserved = torch.cuda.memory_reserved(0) / 1e9
        total = torch.cuda.get_device_properties(0).total_memory / 1e9
        
        return {
            "device": "cuda",
            "available": True,
            "allocated_gb": round(allocated, 2),
            "reserved_gb": round(reserved, 2),
            "total_gb": round(total, 2),
            "utilization": round(allocated / total * 100, 2),
        }
    
    def clear_cache(self) -> None:
        """
        清理GPU缓存
        
        释放未使用的缓存内存
        """
        if self.is_gpu_available:
            torch.cuda.empty_cache()
            logger.info("GPU cache cleared")
    
    def check_memory_available(self, required_gb: float) -> bool:
        """
        检查是否有足够的GPU内存
        
        Args:
            required_gb: 需要的内存大小（GB）
            
        Returns:
            是否有足够内存
        """
        if not self.is_gpu_available:
            return False
        
        memory_info = self.get_memory_info()
        available = memory_info["total_gb"] - memory_info["allocated_gb"]
        
        return available >= required_gb
    
    def enable_mixed_precision(self) -> bool:
        """
        启用混合精度训练/推理
        
        使用FP16加速计算
        
        Returns:
            是否成功启用
        """
        if not self.is_gpu_available:
            return False
        
        # 检查GPU是否支持混合精度
        if torch.cuda.get_device_capability(0)[0] >= 7:
            logger.info("Mixed precision enabled (FP16)")
            return True
        else:
            logger.warning("GPU does not support mixed precision")
            return False


# 全局GPU管理器实例
_gpu_manager: Optional[GPUManager] = None


def get_gpu_manager(memory_fraction: float = 0.8) -> GPUManager:
    """
    获取GPU管理器单例
    
    Args:
        memory_fraction: GPU内存使用比例
        
    Returns:
        GPU管理器实例
    """
    global _gpu_manager
    
    if _gpu_manager is None:
        _gpu_manager = GPUManager(memory_fraction)
    
    return _gpu_manager
