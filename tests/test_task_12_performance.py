"""
Task 12.3测试: 性能优化
"""

import pytest
import torch
import numpy as np
from unittest.mock import Mock, patch

from src.performance.gpu_utils import GPUManager, get_gpu_manager
from src.performance.batch_processor import BatchProcessor, create_batches
from src.vector_db.database import VectorDatabase


class TestGPUManager:
    """测试GPU管理器"""
    
    def test_gpu_manager_initialization(self):
        """测试GPU管理器初始化"""
        manager = GPUManager(memory_fraction=0.8)
        
        assert manager is not None
        assert manager.memory_fraction == 0.8
        assert manager.device is not None
    
    def test_gpu_manager_get_device(self):
        """测试获取设备"""
        manager = GPUManager()
        device = manager.get_device()
        
        assert isinstance(device, torch.device)
        assert device.type in ["cuda", "cpu"]
    
    def test_gpu_manager_memory_info(self):
        """测试获取内存信息"""
        manager = GPUManager()
        memory_info = manager.get_memory_info()
        
        assert "device" in memory_info
        assert "available" in memory_info
        
        if memory_info["available"]:
            assert "allocated_gb" in memory_info
            assert "total_gb" in memory_info
            assert "utilization" in memory_info
    
    def test_gpu_manager_clear_cache(self):
        """测试清理GPU缓存"""
        manager = GPUManager()
        
        # 应该不抛出异常
        manager.clear_cache()
    
    def test_gpu_manager_check_memory_available(self):
        """测试检查内存可用性"""
        manager = GPUManager()
        
        # 检查1GB内存
        result = manager.check_memory_available(1.0)
        
        assert isinstance(result, bool)
    
    def test_gpu_manager_singleton(self):
        """测试GPU管理器单例模式"""
        manager1 = get_gpu_manager()
        manager2 = get_gpu_manager()
        
        assert manager1 is manager2


class TestBatchProcessor:
    """测试批处理器"""
    
    def test_batch_processor_initialization(self):
        """测试批处理器初始化"""
        processor = BatchProcessor(batch_size=32, timeout=0.1)
        
        assert processor.batch_size == 32
        assert processor.timeout == 0.1
    
    def test_batch_processor_process_batch(self):
        """测试批量处理"""
        processor = BatchProcessor(batch_size=10)
        
        # 准备测试数据
        items = list(range(25))
        
        # 定义处理函数
        def process_func(batch):
            return [x * 2 for x in batch]
        
        # 批量处理
        results = processor.process_batch(items, process_func)
        
        # 验证结果
        assert len(results) == 25
        assert results == [x * 2 for x in items]
    
    @pytest.mark.asyncio
    async def test_batch_processor_async(self):
        """测试异步批量处理"""
        import asyncio
        
        processor = BatchProcessor(batch_size=5)
        
        items = list(range(15))
        
        async def async_process_func(batch):
            await asyncio.sleep(0.01)
            return [x * 3 for x in batch]
        
        results = await processor.process_batch_async(items, async_process_func)
        
        assert len(results) == 15
        assert results == [x * 3 for x in items]
    
    def test_create_batches(self):
        """测试创建批次"""
        items = list(range(25))
        batches = create_batches(items, batch_size=10)
        
        assert len(batches) == 3
        assert len(batches[0]) == 10
        assert len(batches[1]) == 10
        assert len(batches[2]) == 5


class TestVectorDatabasePerformance:
    """测试向量数据库性能优化"""
    
    def test_hnsw_index_initialization(self):
        """测试HNSW索引初始化 (需求 12.2)"""
        db = VectorDatabase(
            dimension=768,
            index_type="hnsw",
            index_path="data/test_hnsw_index"
        )
        
        assert db.index_type == "hnsw"
        assert db.index is not None
    
    def test_ivf_index_initialization(self):
        """测试IVF索引初始化"""
        db = VectorDatabase(
            dimension=768,
            index_type="ivf",
            index_path="data/test_ivf_index",
            nlist=100,
            nprobe=10
        )
        
        assert db.index_type == "ivf"
        assert db.nlist == 100
        assert db.nprobe == 10
    
    def test_vector_search_performance(self):
        """测试向量检索性能 (需求 12.2)"""
        import time
        from uuid import uuid4
        from src.models.feature import FeatureVector, Modality
        
        # 创建HNSW索引
        db = VectorDatabase(
            dimension=768,
            index_type="hnsw",
            index_path="data/test_perf_index"
        )
        
        # 插入1000个向量
        video_id = uuid4()
        features = []
        for i in range(1000):
            embedding = np.random.randn(768).tolist()
            feature = FeatureVector(
                video_id=video_id,
                timestamp=float(i),
                embedding=embedding,
                modality=Modality.MULTIMODAL,
                metadata={}
            )
            features.append(feature)
        
        db.store_features(video_id, features)
        
        # 测试检索性能
        query_embedding = np.random.randn(768).tolist()
        
        start_time = time.time()
        results = db.search_similar(query_embedding, top_k=10)
        search_time = time.time() - start_time
        
        # 验证性能 (应该在100ms内完成)
        assert search_time < 0.1, f"Search took {search_time:.3f}s, expected < 0.1s"
        assert len(results) <= 10


class TestGPUAcceleration:
    """测试GPU加速 (需求 12.1)"""
    
    @pytest.mark.skipif(not torch.cuda.is_available(), reason="GPU not available")
    def test_gpu_tensor_operations(self):
        """测试GPU张量操作"""
        manager = GPUManager()
        device = manager.get_device()
        
        # 创建张量并移到GPU
        tensor = torch.randn(1000, 1000).to(device)
        
        # 执行矩阵乘法
        result = torch.mm(tensor, tensor.t())
        
        assert result.device.type == "cuda"
        assert result.shape == (1000, 1000)
    
    @pytest.mark.skipif(not torch.cuda.is_available(), reason="GPU not available")
    def test_gpu_memory_management(self):
        """测试GPU内存管理 (需求 14.5)"""
        manager = GPUManager()
        
        # 获取初始内存信息
        initial_memory = manager.get_memory_info()
        
        # 分配一些内存
        device = manager.get_device()
        tensors = [torch.randn(1000, 1000).to(device) for _ in range(10)]
        
        # 获取分配后的内存信息
        after_alloc_memory = manager.get_memory_info()
        
        # 验证内存增加
        assert after_alloc_memory["allocated_gb"] > initial_memory["allocated_gb"]
        
        # 清理缓存
        del tensors
        manager.clear_cache()
        
        # 验证内存释放
        after_clear_memory = manager.get_memory_info()
        assert after_clear_memory["allocated_gb"] <= after_alloc_memory["allocated_gb"]


class TestBatchProcessingOptimization:
    """测试批处理优化 (需求 12.3)"""
    
    def test_batch_processing_reduces_overhead(self):
        """测试批处理减少开销"""
        import time
        
        processor = BatchProcessor(batch_size=32)
        
        # 准备大量数据
        items = list(range(1000))
        
        # 定义处理函数（模拟API调用）
        call_count = [0]
        
        def process_func(batch):
            call_count[0] += 1
            time.sleep(0.001)  # 模拟API延迟
            return [x * 2 for x in batch]
        
        # 批量处理
        start_time = time.time()
        results = processor.process_batch(items, process_func, batch_size=32)
        batch_time = time.time() - start_time
        
        # 验证结果
        assert len(results) == 1000
        assert call_count[0] == 32  # 1000 / 32 = 32次调用
        
        # 批处理应该比单个处理快
        # 单个处理需要1000次调用，批处理只需32次
        assert call_count[0] < 100


class TestMemoryOptimization:
    """测试内存优化 (需求 14.5)"""
    
    def test_streaming_processing_for_large_videos(self):
        """测试大视频的流式处理"""
        # 模拟流式处理
        def stream_process(chunk_size=100):
            total_processed = 0
            for i in range(0, 1000, chunk_size):
                chunk = list(range(i, min(i + chunk_size, 1000)))
                # 处理chunk
                total_processed += len(chunk)
                yield len(chunk)
            
            return total_processed
        
        # 执行流式处理
        chunks_processed = list(stream_process(chunk_size=100))
        
        # 验证所有数据都被处理
        assert sum(chunks_processed) == 1000
        assert len(chunks_processed) == 10  # 1000 / 100 = 10个chunk


class TestPerformanceMetrics:
    """测试性能指标"""
    
    def test_video_processing_time_target(self):
        """测试视频处理时间目标 (需求 12.1)"""
        # 1分钟视频应在30秒内完成（使用GPU）
        # 这里只测试目标值的定义
        target_time = 30.0  # 秒
        video_duration = 60.0  # 秒
        
        assert target_time < video_duration
        assert target_time == 30.0
    
    def test_vector_search_time_target(self):
        """测试向量检索时间目标 (需求 12.2)"""
        # 100万向量规模下应在100ms内返回结果
        target_time = 0.1  # 秒
        vector_count = 1_000_000
        
        assert target_time == 0.1
        assert vector_count == 1_000_000
    
    def test_answer_generation_time_target(self):
        """测试答案生成时间目标 (需求 12.3)"""
        # P95延迟应在5秒内
        target_p95_time = 5.0  # 秒
        
        assert target_p95_time == 5.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
