"""
动态GPU资源管理 (需求 20.3)
支持根据负载动态调整GPU资源
"""

import os
import time
from typing import List, Optional, Dict
from dataclasses import dataclass
from enum import Enum
import threading


class GPUStatus(Enum):
    """GPU状态"""
    IDLE = "idle"
    BUSY = "busy"
    OVERLOADED = "overloaded"
    ERROR = "error"


@dataclass
class GPUInfo:
    """GPU信息"""
    device_id: int
    name: str
    memory_total: int  # MB
    memory_used: int  # MB
    memory_free: int  # MB
    utilization: float  # 0-100
    temperature: float  # Celsius
    status: GPUStatus


class GPUManager:
    """
    GPU资源管理器
    
    功能:
    - 监控GPU使用情况
    - 动态分配GPU资源
    - 负载均衡
    - 自动故障转移
    """
    
    def __init__(self):
        self.gpus: List[GPUInfo] = []
        self.gpu_locks: Dict[int, threading.Lock] = {}
        self.monitoring = False
        self.monitor_thread: Optional[threading.Thread] = None
        
        # 检测可用GPU
        self._detect_gpus()
    
    def _detect_gpus(self):
        """检测系统中的GPU"""
        try:
            import torch
            if torch.cuda.is_available():
                num_gpus = torch.cuda.device_count()
                for i in range(num_gpus):
                    self.gpus.append(GPUInfo(
                        device_id=i,
                        name=torch.cuda.get_device_name(i),
                        memory_total=torch.cuda.get_device_properties(i).total_memory // (1024**2),
                        memory_used=0,
                        memory_free=0,
                        utilization=0.0,
                        temperature=0.0,
                        status=GPUStatus.IDLE
                    ))
                    self.gpu_locks[i] = threading.Lock()
                
                print(f"Detected {num_gpus} GPU(s)")
            else:
                print("No GPU detected, using CPU")
        except ImportError:
            print("PyTorch not installed, GPU detection skipped")
    
    def get_available_gpus(self) -> List[int]:
        """
        获取可用的GPU列表
        
        Returns:
            可用GPU的device_id列表
        """
        return [gpu.device_id for gpu in self.gpus if gpu.status != GPUStatus.ERROR]
    
    def get_best_gpu(self) -> Optional[int]:
        """
        获取最佳GPU (负载最低)
        
        Returns:
            最佳GPU的device_id，如果没有可用GPU则返回None
        """
        available_gpus = [gpu for gpu in self.gpus if gpu.status != GPUStatus.ERROR]
        
        if not available_gpus:
            return None
        
        # 选择利用率最低的GPU
        best_gpu = min(available_gpus, key=lambda g: g.utilization)
        return best_gpu.device_id
    
    def allocate_gpu(self, required_memory: int = 0) -> Optional[int]:
        """
        分配GPU资源
        
        Args:
            required_memory: 需要的显存大小 (MB)
            
        Returns:
            分配的GPU device_id，如果无法分配则返回None
        """
        for gpu in self.gpus:
            if gpu.status == GPUStatus.ERROR:
                continue
            
            # 检查显存是否足够
            if required_memory > 0 and gpu.memory_free < required_memory:
                continue
            
            # 检查利用率
            if gpu.utilization > 90:
                continue
            
            # 尝试获取锁
            if self.gpu_locks[gpu.device_id].acquire(blocking=False):
                return gpu.device_id
        
        return None
    
    def release_gpu(self, device_id: int):
        """
        释放GPU资源
        
        Args:
            device_id: GPU device_id
        """
        if device_id in self.gpu_locks:
            try:
                self.gpu_locks[device_id].release()
            except RuntimeError:
                pass  # 锁未被持有
    
    def update_gpu_stats(self):
        """更新GPU统计信息"""
        try:
            import torch
            if not torch.cuda.is_available():
                return
            
            for gpu in self.gpus:
                try:
                    # 更新显存使用
                    memory_allocated = torch.cuda.memory_allocated(gpu.device_id) // (1024**2)
                    memory_reserved = torch.cuda.memory_reserved(gpu.device_id) // (1024**2)
                    
                    gpu.memory_used = memory_reserved
                    gpu.memory_free = gpu.memory_total - gpu.memory_reserved
                    
                    # 尝试获取GPU利用率 (需要nvidia-ml-py3)
                    try:
                        import pynvml
                        pynvml.nvmlInit()
                        handle = pynvml.nvmlDeviceGetHandleByIndex(gpu.device_id)
                        
                        # 获取利用率
                        utilization = pynvml.nvmlDeviceGetUtilizationRates(handle)
                        gpu.utilization = utilization.gpu
                        
                        # 获取温度
                        temperature = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
                        gpu.temperature = temperature
                        
                        # 更新状态
                        if gpu.utilization < 50:
                            gpu.status = GPUStatus.IDLE
                        elif gpu.utilization < 90:
                            gpu.status = GPUStatus.BUSY
                        else:
                            gpu.status = GPUStatus.OVERLOADED
                        
                        pynvml.nvmlShutdown()
                    except ImportError:
                        # nvidia-ml-py3未安装，使用简单估算
                        gpu.utilization = (gpu.memory_used / gpu.memory_total) * 100
                        gpu.status = GPUStatus.IDLE if gpu.utilization < 50 else GPUStatus.BUSY
                
                except Exception as e:
                    print(f"Error updating GPU {gpu.device_id} stats: {e}")
                    gpu.status = GPUStatus.ERROR
        
        except ImportError:
            pass
    
    def start_monitoring(self, interval: int = 5):
        """
        启动GPU监控
        
        Args:
            interval: 监控间隔 (秒)
        """
        if self.monitoring:
            return
        
        self.monitoring = True
        
        def monitor_loop():
            while self.monitoring:
                self.update_gpu_stats()
                time.sleep(interval)
        
        self.monitor_thread = threading.Thread(target=monitor_loop, daemon=True)
        self.monitor_thread.start()
    
    def stop_monitoring(self):
        """停止GPU监控"""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=10)
    
    def get_gpu_stats(self) -> List[Dict]:
        """
        获取所有GPU的统计信息
        
        Returns:
            GPU统计信息列表
        """
        return [
            {
                "device_id": gpu.device_id,
                "name": gpu.name,
                "memory_total_mb": gpu.memory_total,
                "memory_used_mb": gpu.memory_used,
                "memory_free_mb": gpu.memory_free,
                "utilization_percent": gpu.utilization,
                "temperature_celsius": gpu.temperature,
                "status": gpu.status.value
            }
            for gpu in self.gpus
        ]
    
    def set_device(self, device_id: Optional[int] = None) -> str:
        """
        设置当前使用的GPU设备
        
        Args:
            device_id: GPU device_id，None表示自动选择
            
        Returns:
            设备字符串 ("cuda:0", "cuda:1", "cpu")
        """
        try:
            import torch
            
            if not torch.cuda.is_available():
                return "cpu"
            
            if device_id is None:
                device_id = self.get_best_gpu()
            
            if device_id is not None:
                os.environ["CUDA_VISIBLE_DEVICES"] = str(device_id)
                return f"cuda:{device_id}"
            else:
                return "cpu"
        
        except ImportError:
            return "cpu"
    
    def enable_multi_gpu(self) -> bool:
        """
        启用多GPU并行
        
        Returns:
            是否成功启用
        """
        try:
            import torch
            
            if not torch.cuda.is_available():
                return False
            
            num_gpus = len(self.get_available_gpus())
            if num_gpus > 1:
                # 设置所有可用GPU
                gpu_ids = ",".join(str(i) for i in self.get_available_gpus())
                os.environ["CUDA_VISIBLE_DEVICES"] = gpu_ids
                print(f"Enabled multi-GPU with {num_gpus} GPUs: {gpu_ids}")
                return True
            
            return False
        
        except ImportError:
            return False


# 全局GPU管理器实例
_gpu_manager: Optional[GPUManager] = None


def get_gpu_manager() -> GPUManager:
    """
    获取全局GPU管理器实例
    
    Returns:
        GPU管理器实例
    """
    global _gpu_manager
    
    if _gpu_manager is None:
        _gpu_manager = GPUManager()
        _gpu_manager.start_monitoring()
    
    return _gpu_manager


def auto_select_device() -> str:
    """
    自动选择最佳设备
    
    Returns:
        设备字符串 ("cuda:0", "cpu")
    """
    manager = get_gpu_manager()
    return manager.set_device()
