"""
向量数据库分片支持 (需求 20.2)
支持随着视频数量增长进行数据库分片
"""

import hashlib
from typing import List, Optional, Tuple
import numpy as np
from dataclasses import dataclass

from src.vector_db.database import VectorDatabase


@dataclass
class ShardConfig:
    """分片配置"""
    shard_id: int
    host: str
    port: int
    index_path: str
    video_count: int = 0
    max_videos: int = 10000  # 每个分片最大视频数


class ShardedVectorDatabase:
    """
    分片向量数据库
    
    支持水平扩展，根据视频ID进行一致性哈希分片
    """
    
    def __init__(self, shard_configs: List[ShardConfig]):
        """
        初始化分片数据库
        
        Args:
            shard_configs: 分片配置列表
        """
        self.shards: List[VectorDatabase] = []
        self.shard_configs = shard_configs
        
        # 初始化每个分片
        for config in shard_configs:
            db = VectorDatabase(
                dimension=768,  # 默认维度
                index_path=config.index_path
            )
            self.shards.append(db)
    
    def _get_shard_id(self, video_id: str) -> int:
        """
        根据视频ID计算分片ID (一致性哈希)
        
        Args:
            video_id: 视频ID
            
        Returns:
            分片ID
        """
        # 使用MD5哈希确保均匀分布
        hash_value = int(hashlib.md5(video_id.encode()).hexdigest(), 16)
        return hash_value % len(self.shards)
    
    def get_shard(self, video_id: str) -> VectorDatabase:
        """
        获取视频对应的分片
        
        Args:
            video_id: 视频ID
            
        Returns:
            对应的向量数据库分片
        """
        shard_id = self._get_shard_id(video_id)
        return self.shards[shard_id]
    
    def store_features(
        self,
        video_id: str,
        features: List[np.ndarray],
        timestamps: List[float],
        metadata: Optional[dict] = None
    ) -> bool:
        """
        存储特征向量到对应分片
        
        Args:
            video_id: 视频ID
            features: 特征向量列表
            timestamps: 时间戳列表
            metadata: 元数据
            
        Returns:
            是否成功
        """
        shard = self.get_shard(video_id)
        return shard.store_features(video_id, features, timestamps, metadata)
    
    def search_similar(
        self,
        query_embedding: np.ndarray,
        video_id: str,
        top_k: int = 5
    ) -> List[Tuple[float, float, dict]]:
        """
        在指定视频的分片中搜索相似向量
        
        Args:
            query_embedding: 查询向量
            video_id: 视频ID
            top_k: 返回结果数量
            
        Returns:
            相似度结果列表 [(similarity, timestamp, metadata), ...]
        """
        shard = self.get_shard(video_id)
        return shard.search_similar(query_embedding, video_id, top_k)
    
    def search_all_shards(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5
    ) -> List[Tuple[str, float, float, dict]]:
        """
        在所有分片中搜索相似向量
        
        Args:
            query_embedding: 查询向量
            top_k: 每个分片返回的结果数量
            
        Returns:
            相似度结果列表 [(video_id, similarity, timestamp, metadata), ...]
        """
        all_results = []
        
        # 并行搜索所有分片
        for shard_id, shard in enumerate(self.shards):
            try:
                # 搜索当前分片
                results = shard.search_all(query_embedding, top_k)
                all_results.extend(results)
            except Exception as e:
                print(f"Error searching shard {shard_id}: {e}")
                continue
        
        # 按相似度排序并返回top_k
        all_results.sort(key=lambda x: x[1], reverse=True)
        return all_results[:top_k]
    
    def delete_video(self, video_id: str) -> bool:
        """
        从对应分片删除视频
        
        Args:
            video_id: 视频ID
            
        Returns:
            是否成功
        """
        shard = self.get_shard(video_id)
        return shard.delete_video(video_id)
    
    def get_shard_stats(self) -> List[dict]:
        """
        获取所有分片的统计信息
        
        Returns:
            分片统计信息列表
        """
        stats = []
        for i, (shard, config) in enumerate(zip(self.shards, self.shard_configs)):
            stats.append({
                "shard_id": i,
                "host": config.host,
                "port": config.port,
                "video_count": config.video_count,
                "max_videos": config.max_videos,
                "utilization": config.video_count / config.max_videos if config.max_videos > 0 else 0,
                "index_size": shard.get_index_size() if hasattr(shard, 'get_index_size') else 0
            })
        return stats
    
    def rebalance_shards(self) -> bool:
        """
        重新平衡分片 (当某些分片过载时)
        
        Returns:
            是否成功
        """
        # TODO: 实现分片重平衡逻辑
        # 1. 识别过载的分片
        # 2. 将部分数据迁移到新分片
        # 3. 更新路由表
        pass
    
    def add_shard(self, config: ShardConfig) -> bool:
        """
        添加新分片 (动态扩展)
        
        Args:
            config: 新分片配置
            
        Returns:
            是否成功
        """
        try:
            # 创建新分片
            new_shard = VectorDatabase(
                dimension=768,
                index_path=config.index_path
            )
            
            # 添加到分片列表
            self.shards.append(new_shard)
            self.shard_configs.append(config)
            
            # TODO: 触发数据重平衡
            # self.rebalance_shards()
            
            return True
        except Exception as e:
            print(f"Error adding shard: {e}")
            return False


class ConsistentHashRing:
    """
    一致性哈希环
    
    用于更平滑的分片扩展，减少数据迁移
    """
    
    def __init__(self, nodes: List[str], virtual_nodes: int = 150):
        """
        初始化一致性哈希环
        
        Args:
            nodes: 节点列表
            virtual_nodes: 每个物理节点的虚拟节点数
        """
        self.virtual_nodes = virtual_nodes
        self.ring = {}
        self.sorted_keys = []
        
        for node in nodes:
            self.add_node(node)
    
    def _hash(self, key: str) -> int:
        """计算哈希值"""
        return int(hashlib.md5(key.encode()).hexdigest(), 16)
    
    def add_node(self, node: str):
        """添加节点"""
        for i in range(self.virtual_nodes):
            virtual_key = f"{node}:{i}"
            hash_value = self._hash(virtual_key)
            self.ring[hash_value] = node
        
        self.sorted_keys = sorted(self.ring.keys())
    
    def remove_node(self, node: str):
        """移除节点"""
        for i in range(self.virtual_nodes):
            virtual_key = f"{node}:{i}"
            hash_value = self._hash(virtual_key)
            if hash_value in self.ring:
                del self.ring[hash_value]
        
        self.sorted_keys = sorted(self.ring.keys())
    
    def get_node(self, key: str) -> str:
        """获取key对应的节点"""
        if not self.ring:
            return None
        
        hash_value = self._hash(key)
        
        # 二分查找第一个大于等于hash_value的节点
        for ring_key in self.sorted_keys:
            if ring_key >= hash_value:
                return self.ring[ring_key]
        
        # 如果没找到，返回第一个节点（环形）
        return self.ring[self.sorted_keys[0]]


# 全局分片数据库实例
_sharded_db: Optional[ShardedVectorDatabase] = None


def get_sharded_database() -> ShardedVectorDatabase:
    """
    获取全局分片数据库实例
    
    Returns:
        分片数据库实例
    """
    global _sharded_db
    
    if _sharded_db is None:
        # 默认配置：单分片
        default_config = [
            ShardConfig(
                shard_id=0,
                host="localhost",
                port=6333,
                index_path="data/vector_db/shard_0.index"
            )
        ]
        _sharded_db = ShardedVectorDatabase(default_config)
    
    return _sharded_db


def init_sharded_database(configs: List[ShardConfig]):
    """
    初始化分片数据库
    
    Args:
        configs: 分片配置列表
    """
    global _sharded_db
    _sharded_db = ShardedVectorDatabase(configs)
