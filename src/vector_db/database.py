"""
向量数据库实现 - 使用FAISS进行高效向量索引和检索
"""

import logging
import os
import pickle
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

import faiss
import numpy as np

from src.models.feature import FeatureVector, Modality

logger = logging.getLogger(__name__)


class SearchResult:
    """搜索结果"""

    def __init__(
        self,
        video_id: UUID,
        timestamp: float,
        similarity: float,
        feature: Optional[FeatureVector],
    ):
        self.video_id = video_id
        self.timestamp = timestamp
        self.similarity = similarity
        self.feature = feature


class VectorDatabase:
    """
    向量数据库模块 - 使用FAISS进行特征向量的存储和检索
    
    实现任务 6.1, 6.2, 6.4:
    - FAISS向量索引
    - 余弦相似度检索
    - 向量数据管理
    """

    def __init__(
        self,
        dimension: int = 512,
        index_type: str = "flat",
        index_path: Optional[str] = None,
        nlist: int = 100,
        nprobe: int = 10,
    ):
        """
        初始化向量数据库 (任务 6.1, Task 12.3)

        Args:
            dimension: 向量维度
            index_type: 索引类型 ('flat', 'hnsw', 'ivf')
            index_path: 索引持久化路径
            nlist: IVF索引的聚类中心数
            nprobe: IVF索引的搜索聚类数
        """
        self.dimension = dimension
        self.index_type = index_type
        self.index_path = index_path or "data/vector_index"
        self.nlist = nlist
        self.nprobe = nprobe

        # 初始化FAISS索引 (Task 12.3 - 优化向量检索性能)
        if index_type == "flat":
            # IndexFlatIP: 精确内积搜索（用于余弦相似度）
            self.index = faiss.IndexFlatIP(dimension)
        elif index_type == "hnsw":
            # IndexHNSWFlat: HNSW近似搜索，更快且精度高 (需求 12.2)
            # M=32: 每个节点的连接数，越大精度越高但内存占用越大
            # efConstruction=40: 构建时的搜索深度
            self.index = faiss.IndexHNSWFlat(dimension, 32)
            self.index.hnsw.efConstruction = 40
            self.index.hnsw.efSearch = 16  # 搜索时的深度
            logger.info("Using HNSW index for optimized vector retrieval")
        elif index_type == "ivf":
            # IVF索引: 倒排文件索引，适合大规模数据
            quantizer = faiss.IndexFlatIP(dimension)
            self.index = faiss.IndexIVFFlat(quantizer, dimension, nlist)
            self.index.nprobe = nprobe
            logger.info(f"Using IVF index with nlist={nlist}, nprobe={nprobe}")
        else:
            raise ValueError(f"Unsupported index type: {index_type}")

        # 元数据存储：映射FAISS索引ID到特征向量信息
        # v2 entry: (video_id, timestamp, feature_id, feature_payload).
        # The first three fields remain compatible with old persisted indexes.
        self.metadata: Dict[int, Tuple[Any, ...]] = {}

        # 视频到索引ID的映射，用于快速查询和删除
        # key: video_id, value: list of FAISS index IDs
        self.video_to_indices: Dict[UUID, List[int]] = {}

        # 当前索引计数器
        self.next_index_id = 0

        logger.info(
            f"Initialized VectorDatabase with dimension={dimension}, "
            f"index_type={index_type}"
        )

        # 尝试加载已存在的索引
        if os.path.exists(self._get_index_file_path()):
            self.load_index()

    def _get_index_file_path(self) -> str:
        """获取索引文件路径"""
        return f"{self.index_path}.index"

    def _get_metadata_file_path(self) -> str:
        """获取元数据文件路径"""
        return f"{self.index_path}.metadata"

    def _validate_dimension(self, embedding: List[float]) -> None:
        """
        验证向量维度 (任务 6.1)

        Args:
            embedding: 特征向量

        Raises:
            ValueError: 如果维度不匹配
        """
        if len(embedding) != self.dimension:
            raise ValueError(
                f"Embedding dimension mismatch: expected {self.dimension}, "
                f"got {len(embedding)}"
            )

    def store_features(
        self, video_id: UUID, features: List[FeatureVector]
    ) -> bool:
        """
        存储特征向量 (任务 6.1)

        实现批量向量插入，关联向量与视频ID和时间戳

        Args:
            video_id: 视频ID
            features: 特征向量列表

        Returns:
            是否存储成功
        """
        if not features:
            logger.warning(f"No features to store for video {video_id}")
            return False

        try:
            logger.info(f"Storing {len(features)} features for video {video_id}")

            # 准备向量数据
            embeddings = []
            for feature in features:
                # 验证维度
                self._validate_dimension(feature.embedding)
                embeddings.append(feature.embedding)

            # 转换为numpy数组并归一化（用于余弦相似度）
            embeddings_np = np.array(embeddings, dtype=np.float32)

            # L2归一化（使内积等价于余弦相似度）
            norms = np.linalg.norm(embeddings_np, axis=1, keepdims=True)
            embeddings_np = embeddings_np / (norms + 1e-8)

            # 批量添加到FAISS索引
            start_id = self.next_index_id
            self.index.add(embeddings_np)

            # 更新元数据
            video_indices = []
            for i, feature in enumerate(features):
                index_id = start_id + i
                self.metadata[index_id] = (
                    video_id,
                    feature.timestamp,
                    feature.id,
                    {
                        "embedding": feature.embedding,
                        "modality": feature.modality.value,
                        "metadata": feature.metadata or {},
                    },
                )
                video_indices.append(index_id)

            # 更新视频到索引的映射
            if video_id not in self.video_to_indices:
                self.video_to_indices[video_id] = []
            self.video_to_indices[video_id].extend(video_indices)

            # 更新索引计数器
            self.next_index_id += len(features)

            logger.info(
                f"Successfully stored {len(features)} features for video {video_id}"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to store features for video {video_id}: {e}")
            return False

    def search_similar(
        self,
        query_embedding: List[float],
        top_k: int = 5,
        video_id: Optional[UUID] = None,
    ) -> List[SearchResult]:
        """
        搜索相似向量 (任务 6.2)

        使用余弦相似度检索Top-K最相似的向量。
        当指定 video_id 时，动态扩大搜索范围确保能覆盖该视频的所有向量。

        Args:
            query_embedding: 查询向量
            top_k: 返回结果数量
            video_id: 可选，仅搜索特定视频的向量

        Returns:
            按相似度降序排列的搜索结果列表
        """
        try:
            # 验证维度
            self._validate_dimension(query_embedding)

            # 转换为numpy数组并归一化
            query_np = np.array([query_embedding], dtype=np.float32)
            query_np = query_np / (np.linalg.norm(query_np) + 1e-8)

            # 当指定 video_id 时，必须搜索整个索引才能保证覆盖该视频的所有向量
            # 因为 FAISS 按相似度排序，目标视频的向量可能分散在任意位置
            actual_search_k = top_k
            if video_id is not None:
                total_vectors = self.index.ntotal
                if total_vectors > 0:
                    actual_search_k = total_vectors
                    logger.debug(
                        f"video_id filter active, searching all {total_vectors} vectors"
                    )

            if actual_search_k == 0 or self.index.ntotal == 0:
                return []

            # 检索结果
            similarities, indices = self.index.search(query_np, actual_search_k)

            # 构建搜索结果
            results = []
            for i in range(len(indices[0])):
                index_id = int(indices[0][i])
                similarity = float(similarities[0][i])

                # 跳过无效索引
                if index_id == -1 or index_id not in self.metadata:
                    continue

                # 获取元数据
                vid, timestamp, feature_id, payload = self._unpack_metadata(
                    self.metadata[index_id]
                )

                # 如果指定了video_id，过滤结果
                if video_id is not None and vid != video_id:
                    continue

                # 确保相似度在[0, 1]范围内
                similarity = max(0.0, min(1.0, similarity))

                feature = None
                if payload and payload.get("embedding"):
                    try:
                        feature = FeatureVector(
                            id=feature_id,
                            video_id=vid,
                            timestamp=timestamp,
                            embedding=payload["embedding"],
                            modality=Modality(payload.get("modality", "MULTIMODAL")),
                            metadata=payload.get("metadata") or {},
                        )
                    except Exception as exc:
                        logger.debug("Could not reconstruct feature payload: %s", exc)
                result = SearchResult(
                    video_id=vid,
                    timestamp=timestamp,
                    similarity=similarity,
                    feature=feature,
                )
                results.append(result)

            # 按相似度降序排列，截取 top_k
            results.sort(key=lambda r: r.similarity, reverse=True)
            results = results[:top_k]

            logger.info(f"Found {len(results)} similar vectors")
            return results

        except Exception as e:
            logger.error(f"Failed to search similar vectors: {e}")
            return []

    def get_video_features(
        self, video_id: UUID, sort_by_timestamp: bool = True
    ) -> List[Tuple[float, List[float]]]:
        """
        查询视频的所有特征向量 (任务 6.4)

        Args:
            video_id: 视频ID
            sort_by_timestamp: 是否按时间戳排序

        Returns:
            (timestamp, embedding) 元组列表
        """
        if video_id not in self.video_to_indices:
            logger.warning(f"No features found for video {video_id}")
            return []

        try:
            # 获取该视频的所有索引ID
            index_ids = self.video_to_indices[video_id]

            # 收集特征
            features = []
            for index_id in index_ids:
                if index_id in self.metadata:
                    vid, timestamp, feature_id, payload = self._unpack_metadata(
                        self.metadata[index_id]
                    )

                    # 从FAISS索引获取向量
                    # 注意：FAISS不直接支持按ID获取向量，需要重建或使用其他存储
                    # 这里我们返回元数据，实际向量可以从其他存储获取
                    features.append((timestamp, (payload or {}).get("embedding", [])))

            # 按时间戳排序
            if sort_by_timestamp:
                features.sort(key=lambda x: x[0])

            logger.info(f"Retrieved {len(features)} features for video {video_id}")
            return features

        except Exception as e:
            logger.error(f"Failed to get features for video {video_id}: {e}")
            return []

    def delete_video(self, video_id: UUID) -> bool:
        """
        删除视频的所有特征向量 (任务 6.4)

        实现级联删除

        Args:
            video_id: 视频ID

        Returns:
            是否删除成功
        """
        if video_id not in self.video_to_indices:
            logger.warning(f"No features found for video {video_id}")
            return True  # 没有数据也算成功

        try:
            # 获取该视频的所有索引ID
            index_ids = self.video_to_indices[video_id]

            # 从元数据中删除
            for index_id in index_ids:
                if index_id in self.metadata:
                    del self.metadata[index_id]

            # 从视频映射中删除
            del self.video_to_indices[video_id]

            # 注意：FAISS不支持直接删除向量
            # 在生产环境中，需要定期重建索引以清理已删除的向量
            # 或使用支持删除的索引类型（如IDMap）

            logger.info(
                f"Deleted {len(index_ids)} features for video {video_id}"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to delete features for video {video_id}: {e}")
            return False

    def save_index(self) -> bool:
        """
        持久化索引 (任务 6.1)

        保存FAISS索引和元数据到磁盘

        Returns:
            是否保存成功
        """
        try:
            # 创建目录
            Path(self.index_path).parent.mkdir(parents=True, exist_ok=True)

            # 保存FAISS索引
            index_file = self._get_index_file_path()
            faiss.write_index(self.index, index_file)

            # 保存元数据
            metadata_file = self._get_metadata_file_path()
            with open(metadata_file, "wb") as f:
                pickle.dump(
                    {
                        "metadata": self.metadata,
                        "video_to_indices": self.video_to_indices,
                        "next_index_id": self.next_index_id,
                        "dimension": self.dimension,
                        "index_type": self.index_type,
                    },
                    f,
                )

            logger.info(f"Saved index to {index_file}")
            return True

        except Exception as e:
            logger.error(f"Failed to save index: {e}")
            return False

    def load_index(self) -> bool:
        """
        加载索引 (任务 6.1)

        从磁盘加载FAISS索引和元数据

        Returns:
            是否加载成功
        """
        try:
            index_file = self._get_index_file_path()
            metadata_file = self._get_metadata_file_path()

            if not os.path.exists(index_file) or not os.path.exists(
                metadata_file
            ):
                logger.warning("Index files not found")
                return False

            # 加载FAISS索引
            self.index = faiss.read_index(index_file)

            # 加载元数据
            with open(metadata_file, "rb") as f:
                data = pickle.load(f)
                self.metadata = data["metadata"]
                self.video_to_indices = data["video_to_indices"]
                self.next_index_id = data["next_index_id"]
                self.dimension = data["dimension"]
                self.index_type = data["index_type"]

            logger.info(
                f"Loaded index from {index_file} with {len(self.metadata)} vectors"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to load index: {e}")
            return False

    def update_transcript(self, video_id: str, start_time: float, end_time: float, text: str) -> int:
        """
        将 Whisper 转录文本写入元数据中时间范围重叠的向量条目（Feature 2）。
        返回更新的条目数量。
        """
        updated = 0
        try:
            from uuid import UUID as _UUID
            vid = _UUID(video_id)
            if vid not in self.video_to_indices:
                return 0
            for idx_id in self.video_to_indices[vid]:
                if idx_id not in self.metadata:
                    continue
                entry = self.metadata[idx_id]
                # 元数据格式: (video_id, timestamp, feature_id) 或含 extra dict
                if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                    ts = float(entry[1])
                    if start_time <= ts <= end_time:
                        # v2 payload把原始FeatureVector元数据保存在metadata键下。
                        if len(entry) >= 4 and isinstance(entry[3], dict):
                            payload = entry[3]
                            if "embedding" in payload:
                                payload.setdefault("metadata", {})["transcript"] = text
                            else:  # 兼容早期4字段格式
                                payload["transcript"] = text
                        else:
                            entry_list = list(entry)
                            while len(entry_list) < 4:
                                entry_list.append(None)
                            entry_list[3] = {"transcript": text}
                            self.metadata[idx_id] = tuple(entry_list)
                        updated += 1
        except Exception as e:
            logger.error(f"update_transcript failed: {e}")
        return updated

    @staticmethod
    def _unpack_metadata(entry: Tuple[Any, ...]):
        """Read both legacy 3-field and v2 4-field metadata entries."""
        if len(entry) < 3:
            raise ValueError("invalid vector metadata entry")
        payload = entry[3] if len(entry) >= 4 and isinstance(entry[3], dict) else None
        return entry[0], entry[1], entry[2], payload

    def get_stats(self) -> Dict:
        """
        获取数据库统计信息

        Returns:
            统计信息字典
        """
        return {
            "total_vectors": self.index.ntotal,
            "dimension": self.dimension,
            "index_type": self.index_type,
            "num_videos": len(self.video_to_indices),
            "metadata_entries": len(self.metadata),
        }
