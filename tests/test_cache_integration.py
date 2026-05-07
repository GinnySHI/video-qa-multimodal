"""
缓存集成测试 - Task 11.1, 11.2
"""

import time
from uuid import uuid4

import pytest

from src.cache.redis_cache import RedisCache


@pytest.fixture
def redis_cache():
    """
    创建真实的Redis缓存实例
    
    注意：此测试需要运行Redis服务器
    如果Redis不可用，测试将被跳过
    """
    try:
        cache = RedisCache(
            host="localhost",
            port=6379,
            db=15,  # 使用测试数据库
            default_ttl=10,  # 短TTL用于测试
        )
        
        # 清除测试数据库
        cache.clear_all()
        cache.reset_metrics()
        
        yield cache
        
        # 清理
        cache.clear_all()
        cache.close()
        
    except Exception as e:
        pytest.skip(f"Redis not available: {e}")


class TestRedisCacheIntegration:
    """Redis缓存集成测试"""
    
    def test_cache_answer_flow(self, redis_cache):
        """测试完整的缓存流程 - 需求 19.1, 19.2"""
        video_id = uuid4()
        question = "视频中的主角在做什么？"
        
        answer_data = {
            "text": "主角正在公园里跑步",
            "confidence": 0.85,
            "relevant_segments": [
                {
                    "video_id": str(video_id),
                    "start_time": 10.0,
                    "end_time": 14.0,
                    "transcript": "主角在公园里跑步",
                    "relevance_score": 0.9,
                }
            ],
        }
        
        # 1. 首次查询应该未命中
        result = redis_cache.get_answer(video_id, question)
        assert result is None
        assert redis_cache.metrics.cache_misses == 1
        
        # 2. 设置缓存
        success = redis_cache.set_answer(video_id, question, answer_data)
        assert success is True
        
        # 3. 再次查询应该命中
        result = redis_cache.get_answer(video_id, question)
        assert result is not None
        assert result["text"] == "主角正在公园里跑步"
        assert result["confidence"] == 0.85
        assert redis_cache.metrics.cache_hits == 1
        
        # 4. 验证命中率
        metrics = redis_cache.get_metrics()
        assert metrics["total_requests"] == 2
        assert metrics["hit_rate"] == 0.5
    
    def test_cache_expiration(self, redis_cache):
        """测试缓存过期 - 需求 19.2"""
        video_id = uuid4()
        question = "测试问题"
        answer_data = {"text": "测试答案"}
        
        # 设置短TTL
        redis_cache.set_answer(video_id, question, answer_data, ttl=2)
        
        # 立即查询应该命中
        result = redis_cache.get_answer(video_id, question)
        assert result is not None
        
        # 等待过期
        time.sleep(3)
        
        # 过期后应该未命中
        result = redis_cache.get_answer(video_id, question)
        assert result is None
    
    def test_same_question_different_videos(self, redis_cache):
        """测试相同问题不同视频"""
        video_id1 = uuid4()
        video_id2 = uuid4()
        question = "视频中的主角在做什么？"
        
        # 为两个视频设置不同的答案
        redis_cache.set_answer(video_id1, question, {"text": "答案1"})
        redis_cache.set_answer(video_id2, question, {"text": "答案2"})
        
        # 验证能正确区分
        result1 = redis_cache.get_answer(video_id1, question)
        result2 = redis_cache.get_answer(video_id2, question)
        
        assert result1["text"] == "答案1"
        assert result2["text"] == "答案2"
    
    def test_invalidate_video_cache_integration(self, redis_cache):
        """测试视频缓存失效 - 需求 19.3"""
        video_id = uuid4()
        
        # 为同一视频设置多个问题的缓存
        questions = [
            "视频中的主角在做什么？",
            "视频的背景音乐是什么？",
            "视频在哪里拍摄的？",
        ]
        
        for question in questions:
            redis_cache.set_answer(video_id, question, {"text": f"答案: {question}"})
        
        # 验证所有缓存都存在
        for question in questions:
            result = redis_cache.get_answer(video_id, question)
            assert result is not None
        
        # 清除视频缓存
        deleted_count = redis_cache.invalidate_video_cache(video_id)
        assert deleted_count == 3
        
        # 验证所有缓存都被清除
        for question in questions:
            result = redis_cache.get_answer(video_id, question)
            assert result is None
    
    def test_cache_hit_rate_monitoring(self, redis_cache):
        """测试缓存命中率监控 - 需求 19.4"""
        video_id = uuid4()
        
        # 设置一些缓存
        for i in range(5):
            question = f"问题{i}"
            redis_cache.set_answer(video_id, question, {"text": f"答案{i}"})
        
        # 模拟查询：3次命中，7次未命中
        for i in range(3):
            redis_cache.get_answer(video_id, f"问题{i}")  # 命中
        
        for i in range(5, 12):
            redis_cache.get_answer(video_id, f"问题{i}")  # 未命中
        
        # 验证命中率
        metrics = redis_cache.get_metrics()
        assert metrics["total_requests"] == 10
        assert metrics["cache_hits"] == 3
        assert metrics["cache_misses"] == 7
        assert metrics["hit_rate"] == 0.30  # 正好30%
    
    def test_concurrent_cache_operations(self, redis_cache):
        """测试并发缓存操作"""
        import threading
        
        video_id = uuid4()
        results = []
        
        def cache_operation(thread_id):
            question = f"问题{thread_id}"
            answer_data = {"text": f"答案{thread_id}"}
            
            # 设置缓存
            redis_cache.set_answer(video_id, question, answer_data)
            
            # 获取缓存
            result = redis_cache.get_answer(video_id, question)
            results.append(result is not None)
        
        # 创建多个线程
        threads = []
        for i in range(10):
            thread = threading.Thread(target=cache_operation, args=(i,))
            threads.append(thread)
            thread.start()
        
        # 等待所有线程完成
        for thread in threads:
            thread.join()
        
        # 验证所有操作都成功
        assert all(results)
        assert len(results) == 10
    
    def test_large_answer_caching(self, redis_cache):
        """测试大答案缓存"""
        video_id = uuid4()
        question = "详细描述视频内容"
        
        # 创建大答案数据
        large_answer = {
            "text": "这是一个很长的答案..." * 1000,
            "confidence": 0.85,
            "relevant_segments": [
                {
                    "video_id": str(video_id),
                    "start_time": float(i),
                    "end_time": float(i + 2),
                    "transcript": f"片段{i}的字幕内容",
                    "relevance_score": 0.8,
                }
                for i in range(50)
            ],
        }
        
        # 设置缓存
        success = redis_cache.set_answer(video_id, question, large_answer)
        assert success is True
        
        # 获取缓存
        result = redis_cache.get_answer(video_id, question)
        assert result is not None
        assert len(result["relevant_segments"]) == 50
    
    def test_cache_with_special_characters(self, redis_cache):
        """测试包含特殊字符的问题"""
        video_id = uuid4()
        
        special_questions = [
            "视频中的主角说了什么？包含\"引号\"",
            "视频的标题是：《测试视频》",
            "视频中有emoji吗？😀🎬",
            "问题包含换行\n和制表符\t",
        ]
        
        for question in special_questions:
            answer_data = {"text": f"答案: {question}"}
            
            # 设置缓存
            success = redis_cache.set_answer(video_id, question, answer_data)
            assert success is True
            
            # 获取缓存
            result = redis_cache.get_answer(video_id, question)
            assert result is not None
            assert result["text"] == f"答案: {question}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
