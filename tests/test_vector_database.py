"""
向量数据库模块单元测试

测试任务 6.1, 6.2, 6.4:
- FAISS向量索引
- 向量相似度检索
- 向量数据管理
"""

import os
import tempfile
from uuid import uuid4

import numpy as np
import pytest

from src.models.feature import FeatureVector, Modality
from src.vector_db import SearchResult, VectorDatabase


@pytest.fixture
def temp_index_path():
    """创建临时索引路径"""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield os.path.join(tmpdir, "test_index")


@pytest.fixture
def vector_db(temp_index_path):
    """创建向量数据库实例"""
    return VectorDatabase(dimension=512, index_type="flat", index_path=temp_index_path)


@pytest.fixture
def sample_features():
    """创建示例特征向量"""
    video_id = uuid4()
    features = []

    for i in range(10):
        # 创建归一化的随机向量
        embedding = np.random.randn(512).astype(np.float32)
        embedding = embedding / (np.linalg.norm(embedding) + 1e-8)

        feature = FeatureVector(
            video_id=video_id,
            timestamp=float(i * 2.0),  # 每2秒一个特征
            embedding=embedding.tolist(),
            modality=Modality.MULTIMODAL,
            metadata={"index": str(i)},
        )
        features.append(feature)

    return video_id, features


class TestVectorDatabaseInitialization:
    """测试向量数据库初始化 (任务 6.1)"""

    def test_init_flat_index(self, temp_index_path):
        """测试初始化Flat索引"""
        db = VectorDatabase(dimension=512, index_type="flat", index_path=temp_index_path)
        assert db.dimension == 512
        assert db.index_type == "flat"
        assert db.index.ntotal == 0

    def test_init_hnsw_index(self, temp_index_path):
        """测试初始化HNSW索引"""
        db = VectorDatabase(dimension=768, index_type="hnsw", index_path=temp_index_path)
        assert db.dimension == 768
        assert db.index_type == "hnsw"
        assert db.index.ntotal == 0

    def test_init_invalid_index_type(self, temp_index_path):
        """测试无效的索引类型"""
        with pytest.raises(ValueError, match="Unsupported index type"):
            VectorDatabase(dimension=512, index_type="invalid", index_path=temp_index_path)


class TestVectorStorage:
    """测试向量存储功能 (任务 6.1)"""

    def test_store_features_success(self, vector_db, sample_features):
        """测试成功存储特征向量"""
        video_id, features = sample_features
        result = vector_db.store_features(video_id, features)

        assert result is True
        assert vector_db.index.ntotal == len(features)
        assert video_id in vector_db.video_to_indices
        assert len(vector_db.video_to_indices[video_id]) == len(features)

    def test_store_empty_features(self, vector_db):
        """测试存储空特征列表"""
        video_id = uuid4()
        result = vector_db.store_features(video_id, [])

        assert result is False
        assert vector_db.index.ntotal == 0

    def test_dimension_validation(self, vector_db):
        """测试向量维度验证 (需求 5.2)"""
        video_id = uuid4()

        # 创建错误维度的特征
        wrong_dim_feature = FeatureVector(
            video_id=video_id,
            timestamp=0.0,
            embedding=[0.1] * 256,  # 错误维度
            modality=Modality.VISUAL,
        )

        result = vector_db.store_features(video_id, [wrong_dim_feature])
        assert result is False

    def test_batch_insertion(self, vector_db):
        """测试批量插入 (需求 5.3)"""
        video_id = uuid4()
        features = []

        # 创建100个特征
        for i in range(100):
            embedding = np.random.randn(512).astype(np.float32)
            embedding = embedding / (np.linalg.norm(embedding) + 1e-8)

            feature = FeatureVector(
                video_id=video_id,
                timestamp=float(i),
                embedding=embedding.tolist(),
                modality=Modality.VISUAL,
            )
            features.append(feature)

        result = vector_db.store_features(video_id, features)
        assert result is True
        assert vector_db.index.ntotal == 100

    def test_multiple_videos(self, vector_db):
        """测试存储多个视频的特征"""
        video_ids = [uuid4() for _ in range(3)]

        for video_id in video_ids:
            features = []
            for i in range(5):
                embedding = np.random.randn(512).astype(np.float32)
                embedding = embedding / (np.linalg.norm(embedding) + 1e-8)

                feature = FeatureVector(
                    video_id=video_id,
                    timestamp=float(i),
                    embedding=embedding.tolist(),
                    modality=Modality.VISUAL,
                )
                features.append(feature)

            vector_db.store_features(video_id, features)

        assert vector_db.index.ntotal == 15
        assert len(vector_db.video_to_indices) == 3


class TestSimilaritySearch:
    """测试相似度检索功能 (任务 6.2)"""

    def test_search_similar_basic(self, vector_db, sample_features):
        """测试基本相似度检索 (需求 6.1, 6.2)"""
        video_id, features = sample_features
        vector_db.store_features(video_id, features)

        # 使用第一个特征作为查询
        query_embedding = features[0].embedding
        results = vector_db.search_similar(query_embedding, top_k=5)

        assert len(results) <= 5
        assert len(results) > 0
        assert isinstance(results[0], SearchResult)

    def test_search_results_sorted(self, vector_db, sample_features):
        """测试检索结果按相似度降序排列 (需求 6.2)"""
        video_id, features = sample_features
        vector_db.store_features(video_id, features)

        query_embedding = features[0].embedding
        results = vector_db.search_similar(query_embedding, top_k=5)

        # 验证结果按相似度降序排列
        for i in range(len(results) - 1):
            assert results[i].similarity >= results[i + 1].similarity

    def test_similarity_score_range(self, vector_db, sample_features):
        """测试相似度分数在[0, 1]范围内 (需求 6.4)"""
        video_id, features = sample_features
        vector_db.store_features(video_id, features)

        query_embedding = features[0].embedding
        results = vector_db.search_similar(query_embedding, top_k=5)

        for result in results:
            assert 0.0 <= result.similarity <= 1.0

    def test_top_k_limit(self, vector_db, sample_features):
        """测试Top-K结果数量限制 (需求 6.3)"""
        video_id, features = sample_features
        vector_db.store_features(video_id, features)

        query_embedding = features[0].embedding

        # 测试不同的K值
        for k in [1, 3, 5, 10]:
            results = vector_db.search_similar(query_embedding, top_k=k)
            assert len(results) <= k

    def test_search_by_video_id(self, vector_db):
        """测试按视频ID过滤搜索结果"""
        # 创建两个视频的特征
        video_id1 = uuid4()
        video_id2 = uuid4()

        for video_id in [video_id1, video_id2]:
            features = []
            for i in range(5):
                embedding = np.random.randn(512).astype(np.float32)
                embedding = embedding / (np.linalg.norm(embedding) + 1e-8)

                feature = FeatureVector(
                    video_id=video_id,
                    timestamp=float(i),
                    embedding=embedding.tolist(),
                    modality=Modality.VISUAL,
                )
                features.append(feature)

            vector_db.store_features(video_id, features)

        # 搜索特定视频
        query_embedding = np.random.randn(512).astype(np.float32)
        query_embedding = query_embedding / (np.linalg.norm(query_embedding) + 1e-8)

        results = vector_db.search_similar(
            query_embedding.tolist(), top_k=10, video_id=video_id1
        )

        # 验证所有结果都属于指定视频
        for result in results:
            assert result.video_id == video_id1

    def test_cosine_similarity(self, vector_db):
        """测试余弦相似度计算 (需求 6.1)"""
        video_id = uuid4()

        # 创建两个已知的向量
        vec1 = np.array([1.0, 0.0] + [0.0] * 510, dtype=np.float32)
        vec2 = np.array([1.0, 0.0] + [0.0] * 510, dtype=np.float32)
        vec3 = np.array([0.0, 1.0] + [0.0] * 510, dtype=np.float32)

        # 归一化
        vec1 = vec1 / np.linalg.norm(vec1)
        vec2 = vec2 / np.linalg.norm(vec2)
        vec3 = vec3 / np.linalg.norm(vec3)

        features = [
            FeatureVector(
                video_id=video_id,
                timestamp=0.0,
                embedding=vec1.tolist(),
                modality=Modality.VISUAL,
            ),
            FeatureVector(
                video_id=video_id,
                timestamp=1.0,
                embedding=vec2.tolist(),
                modality=Modality.VISUAL,
            ),
            FeatureVector(
                video_id=video_id,
                timestamp=2.0,
                embedding=vec3.tolist(),
                modality=Modality.VISUAL,
            ),
        ]

        vector_db.store_features(video_id, features)

        # 查询vec1，应该找到vec2（相同方向）
        results = vector_db.search_similar(vec1.tolist(), top_k=2)

        # 第一个结果应该是vec1本身（相似度接近1）
        assert results[0].similarity > 0.99

    def test_search_empty_database(self, vector_db):
        """测试在空数据库中搜索"""
        query_embedding = np.random.randn(512).astype(np.float32)
        query_embedding = query_embedding / np.linalg.norm(query_embedding)

        results = vector_db.search_similar(query_embedding.tolist(), top_k=5)
        assert len(results) == 0


class TestVectorDataManagement:
    """测试向量数据管理功能 (任务 6.4)"""

    def test_get_video_features(self, vector_db, sample_features):
        """测试按视频ID查询特征 (需求 5.4)"""
        video_id, features = sample_features
        vector_db.store_features(video_id, features)

        retrieved_features = vector_db.get_video_features(video_id)

        assert len(retrieved_features) == len(features)

    def test_get_video_features_sorted(self, vector_db, sample_features):
        """测试按时间戳排序返回 (需求 5.5)"""
        video_id, features = sample_features
        vector_db.store_features(video_id, features)

        retrieved_features = vector_db.get_video_features(
            video_id, sort_by_timestamp=True
        )

        # 验证按时间戳排序
        timestamps = [f[0] for f in retrieved_features]
        assert timestamps == sorted(timestamps)

    def test_get_nonexistent_video(self, vector_db):
        """测试查询不存在的视频"""
        nonexistent_id = uuid4()
        features = vector_db.get_video_features(nonexistent_id)

        assert len(features) == 0

    def test_delete_video_cascade(self, vector_db, sample_features):
        """测试级联删除 (需求 5.4, 13.4)"""
        video_id, features = sample_features
        vector_db.store_features(video_id, features)

        # 验证特征已存储
        assert video_id in vector_db.video_to_indices
        assert len(vector_db.metadata) == len(features)

        # 删除视频
        result = vector_db.delete_video(video_id)
        assert result is True

        # 验证元数据已删除
        assert video_id not in vector_db.video_to_indices
        assert len(vector_db.metadata) == 0

    def test_delete_nonexistent_video(self, vector_db):
        """测试删除不存在的视频"""
        nonexistent_id = uuid4()
        result = vector_db.delete_video(nonexistent_id)

        # 应该返回True（没有数据也算成功）
        assert result is True

    def test_delete_one_of_multiple_videos(self, vector_db):
        """测试删除多个视频中的一个"""
        video_ids = [uuid4() for _ in range(3)]

        # 存储多个视频的特征
        for video_id in video_ids:
            features = []
            for i in range(5):
                embedding = np.random.randn(512).astype(np.float32)
                embedding = embedding / np.linalg.norm(embedding)

                feature = FeatureVector(
                    video_id=video_id,
                    timestamp=float(i),
                    embedding=embedding.tolist(),
                    modality=Modality.VISUAL,
                )
                features.append(feature)

            vector_db.store_features(video_id, features)

        # 删除第一个视频
        vector_db.delete_video(video_ids[0])

        # 验证只删除了第一个视频
        assert video_ids[0] not in vector_db.video_to_indices
        assert video_ids[1] in vector_db.video_to_indices
        assert video_ids[2] in vector_db.video_to_indices


class TestIndexPersistence:
    """测试索引持久化功能 (任务 6.1)"""

    def test_save_and_load_index(self, temp_index_path, sample_features):
        """测试保存和加载索引 (需求 13.2)"""
        # 创建数据库并存储特征
        db1 = VectorDatabase(dimension=512, index_type="flat", index_path=temp_index_path)
        video_id, features = sample_features
        db1.store_features(video_id, features)

        # 保存索引
        result = db1.save_index()
        assert result is True

        # 创建新的数据库实例并加载索引
        db2 = VectorDatabase(dimension=512, index_type="flat", index_path=temp_index_path)

        # 验证数据已恢复
        assert db2.index.ntotal == len(features)
        assert video_id in db2.video_to_indices
        assert len(db2.metadata) == len(features)

    def test_load_nonexistent_index(self, temp_index_path):
        """测试加载不存在的索引"""
        db = VectorDatabase(dimension=512, index_type="flat", index_path=temp_index_path)

        # 不应该抛出异常
        assert db.index.ntotal == 0

    def test_persistence_round_trip(self, temp_index_path, sample_features):
        """测试持久化往返 (属性 17)"""
        # 创建数据库并存储特征
        db1 = VectorDatabase(dimension=512, index_type="flat", index_path=temp_index_path)
        video_id, features = sample_features
        db1.store_features(video_id, features)

        # 执行搜索
        query_embedding = features[0].embedding
        results1 = db1.search_similar(query_embedding, top_k=5)

        # 保存索引
        db1.save_index()

        # 加载索引
        db2 = VectorDatabase(dimension=512, index_type="flat", index_path=temp_index_path)

        # 执行相同的搜索
        results2 = db2.search_similar(query_embedding, top_k=5)

        # 验证结果一致
        assert len(results1) == len(results2)
        for r1, r2 in zip(results1, results2):
            assert r1.video_id == r2.video_id
            assert abs(r1.similarity - r2.similarity) < 1e-5


class TestDatabaseStats:
    """测试数据库统计功能"""

    def test_get_stats(self, vector_db, sample_features):
        """测试获取统计信息"""
        video_id, features = sample_features
        vector_db.store_features(video_id, features)

        stats = vector_db.get_stats()

        assert stats["total_vectors"] == len(features)
        assert stats["dimension"] == 512
        assert stats["index_type"] == "flat"
        assert stats["num_videos"] == 1
        assert stats["metadata_entries"] == len(features)

    def test_stats_empty_database(self, vector_db):
        """测试空数据库的统计信息"""
        stats = vector_db.get_stats()

        assert stats["total_vectors"] == 0
        assert stats["num_videos"] == 0
        assert stats["metadata_entries"] == 0


class TestPerformance:
    """测试性能要求"""

    def test_large_scale_storage(self, vector_db):
        """测试大规模向量存储"""
        video_id = uuid4()
        features = []

        # 创建1000个特征
        for i in range(1000):
            embedding = np.random.randn(512).astype(np.float32)
            embedding = embedding / np.linalg.norm(embedding)

            feature = FeatureVector(
                video_id=video_id,
                timestamp=float(i),
                embedding=embedding.tolist(),
                modality=Modality.VISUAL,
            )
            features.append(feature)

        result = vector_db.store_features(video_id, features)
        assert result is True
        assert vector_db.index.ntotal == 1000

    def test_search_performance(self, vector_db):
        """测试检索性能 (需求 6.5, 12.2)"""
        import time

        video_id = uuid4()
        features = []

        # 创建10000个特征
        for i in range(10000):
            embedding = np.random.randn(512).astype(np.float32)
            embedding = embedding / np.linalg.norm(embedding)

            feature = FeatureVector(
                video_id=video_id,
                timestamp=float(i),
                embedding=embedding.tolist(),
                modality=Modality.VISUAL,
            )
            features.append(feature)

        vector_db.store_features(video_id, features)

        # 测试检索性能
        query_embedding = np.random.randn(512).astype(np.float32)
        query_embedding = query_embedding / np.linalg.norm(query_embedding)

        start_time = time.time()
        results = vector_db.search_similar(query_embedding.tolist(), top_k=10)
        elapsed_time = time.time() - start_time

        # 验证检索时间 < 100ms (需求 12.2)
        # 注意：在实际测试中可能需要更大的数据集（100万向量）
        assert elapsed_time < 0.1  # 100ms
        assert len(results) == 10
