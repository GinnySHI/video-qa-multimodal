"""
Redis缓存单元测试 - Task 11.1
"""

import hashlib
import json
import time
from uuid import uuid4

import pytest
from unittest.mock import Mock, patch, MagicMock

from src.cache.redis_cache import RedisCache, CacheMetrics


class TestCacheMetrics:
    """测试缓存指标类"""
    
    def test_initial_metrics(self):
        """测试初始指标"""
        metrics = CacheMetrics()
        assert metrics.total_requests == 0
        assert metrics.cache_hits == 0
        assert metrics.cache_misses == 0
        assert metrics.hit_rate == 0.0
    
    def test_hit_rate_calculation(self):
        """测试命中率计算"""
        metrics = CacheMetrics()
        metrics.total_requests = 100
        metrics.cache_hits = 30
        metrics.cache_misses = 70
        
        assert metrics.hit_rate == 0.30
    
    def test_hit_rate_zero_requests(self):
        """测试零请求时的命中率"""
        metrics = CacheMetrics()
        assert metrics.hit_rate == 0.0
    
    def test_to_dict(self):
        """测试转换为字典"""
        metrics = CacheMetrics(
            total_requests=100,
            cache_hits=30,
            cache_misses=70,
        )
        
        result = metrics.to_dict()
        assert result['total_requests'] == 100
        assert result['cache_hits'] == 30
        assert result['cache_misses'] == 70
        assert result['hit_rate'] == 0.30


class TestRedisCache:
    """测试Redis缓存类"""
    
    @pytest.fixture
    def mock_redis_client(self):
        """模拟Redis客户端"""
        with patch('src.cache.redis_cache.redis.Redis') as mock_redis:
            client = MagicMock()
            client.ping.return_value = True
            mock_redis.return_value = client
            yield client
    
    @pytest.fixture
    def mock_connection_pool(self):
        """模拟Redis连接池"""
        with patch('src.cache.redis_cache.redis.ConnectionPool') as mock_pool:
            yield mock_pool
    
    @pytest.fixture
    def cache(self, mock_redis_client, mock_connection_pool):
        """创建缓存实例"""
        return RedisCache(
            host="localhost",
            port=6379,
            db=0,
            default_ttl=3600,
        )
    
    def test_initialization(self, cache):
        """测试初始化"""
        assert cache.host == "localhost"
        assert cache.port == 6379
        assert cache.db == 0
        assert cache.default_ttl == 3600
        assert cache.metrics.total_requests == 0
    
    def test_generate_cache_key(self, cache):
        """测试缓存键生成 - 需求 19.1"""
        video_id = uuid4()
        question = "视频中的主角在做什么？"
        
        key1 = cache._generate_cache_key(video_id, question)
        key2 = cache._generate_cache_key(video_id, question)
        
        # 相同输入应生成相同的键
        assert key1 == key2
        
        # 键应包含前缀
        assert key1.startswith(cache.KEY_PREFIX_ANSWER)
        
        # 键应该是哈希值
        combined = f"{video_id}:{question.strip().lower()}"
        expected_hash = hashlib.sha256(combined.encode('utf-8')).hexdigest()
        assert expected_hash in key1
    
    def test_generate_cache_key_case_insensitive(self, cache):
        """测试缓存键对大小写不敏感"""
        video_id = uuid4()
        question1 = "视频中的主角在做什么？"
        question2 = "视频中的主角在做什么？"  # 相同问题
        
        key1 = cache._generate_cache_key(video_id, question1)
        key2 = cache._generate_cache_key(video_id, question2)
        
        assert key1 == key2
    
    def test_get_answer_cache_hit(self, cache, mock_redis_client):
        """测试缓存命中 - 需求 19.1"""
        video_id = uuid4()
        question = "测试问题"
        
        # 模拟缓存数据
        cached_data = {
            "text": "测试答案",
            "confidence": 0.85,
            "relevant_segments": [],
        }
        mock_redis_client.get.return_value = json.dumps(cached_data, ensure_ascii=False)
        
        # 获取答案
        result = cache.get_answer(video_id, question)
        
        assert result is not None
        assert result["text"] == "测试答案"
        assert result["confidence"] == 0.85
        assert cache.metrics.cache_hits == 1
        assert cache.metrics.total_requests == 1
    
    def test_get_answer_cache_miss(self, cache, mock_redis_client):
        """测试缓存未命中"""
        video_id = uuid4()
        question = "测试问题"
        
        # 模拟缓存未命中
        mock_redis_client.get.return_value = None
        
        # 获取答案
        result = cache.get_answer(video_id, question)
        
        assert result is None
        assert cache.metrics.cache_misses == 1
        assert cache.metrics.total_requests == 1
    
    def test_set_answer_with_default_ttl(self, cache, mock_redis_client):
        """测试设置答案（默认TTL） - 需求 19.2"""
        video_id = uuid4()
        question = "测试问题"
        answer_data = {
            "text": "测试答案",
            "confidence": 0.85,
        }
        
        # 设置答案
        result = cache.set_answer(video_id, question, answer_data)
        
        assert result is True
        assert cache.metrics.total_set_operations == 1
        
        # 验证调用了setex
        mock_redis_client.setex.assert_called_once()
        call_args = mock_redis_client.setex.call_args
        
        # 验证TTL
        assert call_args[0][1] == 3600  # 默认TTL
    
    def test_set_answer_with_custom_ttl(self, cache, mock_redis_client):
        """测试设置答案（自定义TTL） - 需求 19.2"""
        video_id = uuid4()
        question = "测试问题"
        answer_data = {"text": "测试答案"}
        custom_ttl = 7200
        
        # 设置答案
        result = cache.set_answer(video_id, question, answer_data, ttl=custom_ttl)
        
        assert result is True
        
        # 验证调用了setex with custom TTL
        call_args = mock_redis_client.setex.call_args
        assert call_args[0][1] == custom_ttl
    
    def test_set_answer_adds_timestamp(self, cache, mock_redis_client):
        """测试设置答案时添加时间戳"""
        video_id = uuid4()
        question = "测试问题"
        answer_data = {"text": "测试答案"}
        
        # 设置答案
        cache.set_answer(video_id, question, answer_data)
        
        # 验证添加了cached_at字段
        assert "cached_at" in answer_data
        assert isinstance(answer_data["cached_at"], float)
    
    def test_invalidate_video_cache(self, cache, mock_redis_client):
        """测试清除视频缓存 - 需求 19.3"""
        video_id = uuid4()
        
        # 模拟缓存键集合
        cache_keys = {"key1", "key2", "key3"}
        mock_redis_client.smembers.return_value = cache_keys
        mock_redis_client.delete.return_value = 3
        
        # 清除缓存
        deleted_count = cache.invalidate_video_cache(video_id)
        
        assert deleted_count == 3
        assert cache.metrics.total_delete_operations == 1
        
        # 验证调用了delete
        mock_redis_client.delete.assert_called()
    
    def test_invalidate_video_cache_no_entries(self, cache, mock_redis_client):
        """测试清除不存在的视频缓存"""
        video_id = uuid4()
        
        # 模拟没有缓存键
        mock_redis_client.smembers.return_value = set()
        
        # 清除缓存
        deleted_count = cache.invalidate_video_cache(video_id)
        
        assert deleted_count == 0
    
    def test_get_metrics(self, cache):
        """测试获取性能指标 - 需求 19.4"""
        # 模拟一些操作
        cache.metrics.total_requests = 100
        cache.metrics.cache_hits = 35
        cache.metrics.cache_misses = 65
        
        metrics = cache.get_metrics()
        
        assert metrics["total_requests"] == 100
        assert metrics["cache_hits"] == 35
        assert metrics["cache_misses"] == 65
        assert metrics["hit_rate"] == 0.35
    
    def test_get_metrics_warns_low_hit_rate(self, cache, caplog):
        """测试低命中率警告 - 需求 19.4"""
        # 模拟低命中率
        cache.metrics.total_requests = 100
        cache.metrics.cache_hits = 20  # 20% < 30%
        cache.metrics.cache_misses = 80
        
        with caplog.at_level("WARNING"):
            metrics = cache.get_metrics()
        
        assert metrics["hit_rate"] == 0.20
        assert "below target 30%" in caplog.text
    
    def test_reset_metrics(self, cache):
        """测试重置指标"""
        # 设置一些指标
        cache.metrics.total_requests = 100
        cache.metrics.cache_hits = 30
        
        # 重置
        cache.reset_metrics()
        
        assert cache.metrics.total_requests == 0
        assert cache.metrics.cache_hits == 0
    
    def test_clear_all(self, cache, mock_redis_client):
        """测试清除所有缓存"""
        # 模拟缓存键
        mock_redis_client.keys.side_effect = [
            ["answer_key1", "answer_key2"],
            ["video_key1"],
        ]
        mock_redis_client.delete.return_value = 3
        
        # 清除所有缓存
        result = cache.clear_all()
        
        assert result is True
        mock_redis_client.delete.assert_called_once()
    
    def test_health_check_healthy(self, cache, mock_redis_client):
        """测试健康检查（健康状态）"""
        mock_redis_client.ping.return_value = True
        mock_redis_client.info.return_value = {
            "redis_version": "6.2.0",
            "used_memory_human": "1.5M",
            "connected_clients": 5,
        }
        
        health = cache.health_check()
        
        assert health["status"] == "healthy"
        assert health["connected"] is True
        assert health["redis_version"] == "6.2.0"
        assert "metrics" in health
    
    def test_health_check_unhealthy(self, cache, mock_redis_client):
        """测试健康检查（不健康状态）"""
        from redis.exceptions import ConnectionError
        
        mock_redis_client.ping.side_effect = ConnectionError("Connection failed")
        
        health = cache.health_check()
        
        assert health["status"] == "unhealthy"
        assert health["connected"] is False
        assert "error" in health


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
