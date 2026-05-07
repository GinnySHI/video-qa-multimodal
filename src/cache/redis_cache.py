"""
Redis缓存层实现 - Task 11.1
"""

import hashlib
import json
import logging
import time
from dataclasses import dataclass, asdict
from typing import Optional, Dict, Any
from uuid import UUID

import redis
from redis.exceptions import RedisError, ConnectionError, TimeoutError

logger = logging.getLogger(__name__)


@dataclass
class CacheMetrics:
    """缓存性能指标"""
    
    total_requests: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    cache_errors: int = 0
    total_set_operations: int = 0
    total_delete_operations: int = 0
    
    @property
    def hit_rate(self) -> float:
        """计算缓存命中率"""
        if self.total_requests == 0:
            return 0.0
        return self.cache_hits / self.total_requests
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        data = asdict(self)
        data['hit_rate'] = self.hit_rate
        return data


class RedisCache:
    """
    Redis缓存服务
    
    实现答案缓存、过期时间管理和性能监控
    验证需求: 19.1, 19.2, 19.4
    """
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 6379,
        db: int = 0,
        password: Optional[str] = None,
        default_ttl: int = 3600,  # 默认1小时过期
        connection_timeout: int = 5,
        socket_timeout: int = 5,
        max_connections: int = 50,
    ):
        """
        初始化Redis缓存
        
        Args:
            host: Redis主机地址
            port: Redis端口
            db: Redis数据库编号
            password: Redis密码
            default_ttl: 默认过期时间（秒）
            connection_timeout: 连接超时时间（秒）
            socket_timeout: Socket超时时间（秒）
            max_connections: 最大连接数
        """
        self.host = host
        self.port = port
        self.db = db
        self.default_ttl = default_ttl
        
        # 初始化Redis连接池
        try:
            self.pool = redis.ConnectionPool(
                host=host,
                port=port,
                db=db,
                password=password,
                decode_responses=True,
                max_connections=max_connections,
                socket_timeout=socket_timeout,
                socket_connect_timeout=connection_timeout,
            )
            self.client = redis.Redis(connection_pool=self.pool)
            
            # 测试连接
            self.client.ping()
            logger.info(f"Redis cache connected to {host}:{port}/{db}")
            
        except (ConnectionError, TimeoutError) as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise RuntimeError(f"Redis connection failed: {e}")
        
        # 初始化性能指标
        self.metrics = CacheMetrics()
        
        # 缓存键前缀
        self.KEY_PREFIX_ANSWER = "qa:answer:"
        self.KEY_PREFIX_VIDEO = "qa:video:"
    
    def _generate_cache_key(self, video_id: UUID, question: str) -> str:
        """
        生成缓存键
        
        使用 hash(videoId + question) 作为缓存键
        验证需求: 19.1
        
        Args:
            video_id: 视频ID
            question: 问题文本
        
        Returns:
            缓存键字符串
        """
        # 组合video_id和question
        combined = f"{video_id}:{question.strip().lower()}"
        
        # 计算SHA256哈希
        hash_value = hashlib.sha256(combined.encode('utf-8')).hexdigest()
        
        # 返回带前缀的键
        return f"{self.KEY_PREFIX_ANSWER}{hash_value}"
    
    def get_answer(self, video_id: UUID, question: str) -> Optional[Dict[str, Any]]:
        """
        从缓存获取答案
        
        验证需求: 19.1 - 相同问题被重复提问时，系统应从缓存返回答案
        
        Args:
            video_id: 视频ID
            question: 问题文本
        
        Returns:
            缓存的答案数据，如果不存在则返回None
        """
        self.metrics.total_requests += 1
        
        try:
            cache_key = self._generate_cache_key(video_id, question)
            
            # 从Redis获取数据
            cached_data = self.client.get(cache_key)
            
            if cached_data:
                self.metrics.cache_hits += 1
                logger.info(f"Cache hit for video {video_id}, hit rate: {self.metrics.hit_rate:.2%}")
                
                # 解析JSON数据
                answer_data = json.loads(cached_data)
                return answer_data
            else:
                self.metrics.cache_misses += 1
                logger.debug(f"Cache miss for video {video_id}")
                return None
                
        except RedisError as e:
            self.metrics.cache_errors += 1
            logger.error(f"Redis error while getting answer: {e}")
            return None
        except json.JSONDecodeError as e:
            self.metrics.cache_errors += 1
            logger.error(f"Failed to decode cached answer: {e}")
            return None
        except Exception as e:
            self.metrics.cache_errors += 1
            logger.error(f"Unexpected error while getting answer from cache: {e}")
            return None
    
    def set_answer(
        self,
        video_id: UUID,
        question: str,
        answer_data: Dict[str, Any],
        ttl: Optional[int] = None,
    ) -> bool:
        """
        缓存答案
        
        验证需求: 19.2 - 缓存答案时，系统应设置合理的过期时间
        
        Args:
            video_id: 视频ID
            question: 问题文本
            answer_data: 答案数据
            ttl: 过期时间（秒），如果为None则使用默认值
        
        Returns:
            是否成功缓存
        """
        self.metrics.total_set_operations += 1
        
        try:
            cache_key = self._generate_cache_key(video_id, question)
            
            # 使用默认TTL或指定的TTL
            expiration = ttl if ttl is not None else self.default_ttl
            
            # 添加缓存时间戳
            answer_data['cached_at'] = time.time()
            
            # 序列化为JSON
            cached_value = json.dumps(answer_data, ensure_ascii=False)
            
            # 存储到Redis并设置过期时间
            self.client.setex(cache_key, expiration, cached_value)
            
            # 将video_id添加到视频相关的缓存键集合（用于批量清除）
            video_key_set = f"{self.KEY_PREFIX_VIDEO}{video_id}"
            self.client.sadd(video_key_set, cache_key)
            # 为视频键集合也设置过期时间（稍长一些）
            self.client.expire(video_key_set, expiration + 3600)
            
            logger.debug(f"Cached answer for video {video_id} with TTL {expiration}s")
            return True
            
        except RedisError as e:
            self.metrics.cache_errors += 1
            logger.error(f"Redis error while setting answer: {e}")
            return False
        except Exception as e:
            self.metrics.cache_errors += 1
            logger.error(f"Unexpected error while caching answer: {e}")
            return False
    
    def invalidate_video_cache(self, video_id: UUID) -> int:
        """
        清除视频相关的所有缓存
        
        验证需求: 19.3 - 视频内容更新时，系统应清除相关的缓存数据
        
        Args:
            video_id: 视频ID
        
        Returns:
            清除的缓存键数量
        """
        self.metrics.total_delete_operations += 1
        
        try:
            video_key_set = f"{self.KEY_PREFIX_VIDEO}{video_id}"
            
            # 获取该视频的所有缓存键
            cache_keys = self.client.smembers(video_key_set)
            
            if not cache_keys:
                logger.debug(f"No cache entries found for video {video_id}")
                return 0
            
            # 删除所有相关的缓存键
            deleted_count = self.client.delete(*cache_keys)
            
            # 删除视频键集合本身
            self.client.delete(video_key_set)
            
            logger.info(f"Invalidated {deleted_count} cache entries for video {video_id}")
            return deleted_count
            
        except RedisError as e:
            self.metrics.cache_errors += 1
            logger.error(f"Redis error while invalidating video cache: {e}")
            return 0
        except Exception as e:
            self.metrics.cache_errors += 1
            logger.error(f"Unexpected error while invalidating video cache: {e}")
            return 0
    
    def get_metrics(self) -> Dict[str, Any]:
        """
        获取缓存性能指标
        
        验证需求: 19.4 - 系统运行时，应维持缓存命中率在30%以上
        
        Returns:
            性能指标字典
        """
        metrics_dict = self.metrics.to_dict()
        
        # 检查命中率是否达标
        if self.metrics.total_requests >= 10:  # 至少有10个请求才检查
            if self.metrics.hit_rate < 0.30:
                logger.warning(
                    f"Cache hit rate {self.metrics.hit_rate:.2%} is below target 30%"
                )
        
        return metrics_dict
    
    def reset_metrics(self) -> None:
        """重置性能指标"""
        self.metrics = CacheMetrics()
        logger.info("Cache metrics reset")
    
    def clear_all(self) -> bool:
        """
        清除所有缓存（谨慎使用）
        
        Returns:
            是否成功
        """
        try:
            # 查找所有答案缓存键
            answer_keys = self.client.keys(f"{self.KEY_PREFIX_ANSWER}*")
            video_keys = self.client.keys(f"{self.KEY_PREFIX_VIDEO}*")
            
            all_keys = answer_keys + video_keys
            
            if all_keys:
                deleted_count = self.client.delete(*all_keys)
                logger.info(f"Cleared {deleted_count} cache entries")
            else:
                logger.info("No cache entries to clear")
            
            return True
            
        except RedisError as e:
            logger.error(f"Redis error while clearing cache: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error while clearing cache: {e}")
            return False
    
    def health_check(self) -> Dict[str, Any]:
        """
        健康检查
        
        Returns:
            健康状态信息
        """
        try:
            # 测试连接
            ping_result = self.client.ping()
            
            # 获取Redis信息
            info = self.client.info()
            
            return {
                "status": "healthy" if ping_result else "unhealthy",
                "connected": ping_result,
                "redis_version": info.get("redis_version", "unknown"),
                "used_memory_human": info.get("used_memory_human", "unknown"),
                "connected_clients": info.get("connected_clients", 0),
                "metrics": self.get_metrics(),
            }
            
        except RedisError as e:
            logger.error(f"Redis health check failed: {e}")
            return {
                "status": "unhealthy",
                "connected": False,
                "error": str(e),
            }
    
    def close(self) -> None:
        """关闭Redis连接"""
        try:
            if hasattr(self, 'pool'):
                self.pool.disconnect()
                logger.info("Redis connection pool closed")
        except Exception as e:
            logger.error(f"Error closing Redis connection: {e}")
