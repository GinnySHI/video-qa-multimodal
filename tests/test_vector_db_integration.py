"""
向量数据库集成测试

测试向量数据库与特征提取器的集成
"""

import os
import tempfile
from uuid import uuid4

import numpy as np
import pytest

from src.models.feature import FeatureVector, Modality
from src.vector_db import VectorDatabase


@pytest.fixture
def temp_index_path():
    """创建临时索引路径"""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield os.path.join(tmpdir, "test_index")


@pytest.fixture
def vector_db(temp_index_path):
    """创建向量数据库实例"""
    return VectorDatabase(dimension=512, index_type="flat", index_path=temp_index_path)


class TestEndToEndWorkflow:
    """测试端到端工作流程"""

    def test_store_and_retrieve_multimodal_features(self, vector_db):
        """测试存储和检索多模态特征"""
        video_id = uuid4()

        # 模拟视觉特征
        visual_features = []
        for i in range(5):
            embedding = np.random.randn(512).astype(np.float32)
            embedding = embedding / np.linalg.norm(embedding)

            feature = FeatureVector(
                video_id=video_id,
                timestamp=float(i * 2.0),
                embedding=embedding.tolist(),
                modality=Modality.VISUAL,
                metadata={"frame_index": str(i)},
            )
            visual_features.append(feature)

        # 模拟音频特征
        audio_features = []
        for i in range(3):
            embedding = np.random.randn(512).astype(np.float32)
            embedding = embedding / np.linalg.norm(embedding)

            feature = FeatureVector(
                video_id=video_id,
                timestamp=float(i * 3.0),
                embedding=embedding.tolist(),
                modality=Modality.AUDIO,
                metadata={"segment": str(i)},
            )
            audio_features.append(feature)

        # 模拟文本特征
        text_features = []
        for i in range(4):
            embedding = np.random.randn(512).astype(np.float32)
            embedding = embedding / np.linalg.norm(embedding)

            feature = FeatureVector(
                video_id=video_id,
                timestamp=float(i * 2.5),
                embedding=embedding.tolist(),
                modality=Modality.TEXT,
                metadata={"subtitle": f"Text {i}"},
            )
            text_features.append(feature)

        # 存储所有特征
        all_features = visual_features + audio_features + text_features
        result = vector_db.store_features(video_id, all_features)
        assert result is True

        # 检索相似特征
        query_embedding = visual_features[0].embedding
        results = vector_db.search_similar(query_embedding, top_k=5)

        assert len(results) > 0
        assert results[0].video_id == video_id

    def test_multiple_videos_retrieval(self, vector_db):
        """测试多视频检索场景"""
        video_ids = [uuid4() for _ in range(3)]

        # 为每个视频创建特征
        for video_id in video_ids:
            features = []
            for i in range(10):
                embedding = np.random.randn(512).astype(np.float32)
                embedding = embedding / np.linalg.norm(embedding)

                feature = FeatureVector(
                    video_id=video_id,
                    timestamp=float(i),
                    embedding=embedding.tolist(),
                    modality=Modality.MULTIMODAL,
                )
                features.append(feature)

            vector_db.store_features(video_id, features)

        # 全局搜索
        query_embedding = np.random.randn(512).astype(np.float32)
        query_embedding = query_embedding / np.linalg.norm(query_embedding)

        global_results = vector_db.search_similar(query_embedding.tolist(), top_k=15)
        assert len(global_results) <= 15

        # 针对特定视频搜索
        specific_results = vector_db.search_similar(
            query_embedding.tolist(), top_k=10, video_id=video_ids[0]
        )

        # 验证所有结果都属于指定视频
        for result in specific_results:
            assert result.video_id == video_ids[0]

    def test_video_lifecycle(self, vector_db):
        """测试视频生命周期：创建、查询、删除"""
        video_id = uuid4()

        # 1. 创建特征
        features = []
        for i in range(20):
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

        # 2. 查询特征
        retrieved = vector_db.get_video_features(video_id)
        assert len(retrieved) == len(features)

        # 3. 搜索相似特征
        query_embedding = features[0].embedding
        results = vector_db.search_similar(query_embedding, top_k=5, video_id=video_id)
        assert len(results) > 0

        # 4. 删除视频
        vector_db.delete_video(video_id)

        # 5. 验证已删除
        retrieved_after_delete = vector_db.get_video_features(video_id)
        assert len(retrieved_after_delete) == 0

    def test_persistence_with_real_workflow(self, temp_index_path):
        """测试持久化在真实工作流中的表现"""
        video_id = uuid4()

        # 第一阶段：创建数据库并存储特征
        db1 = VectorDatabase(dimension=512, index_type="flat", index_path=temp_index_path)

        features = []
        for i in range(50):
            embedding = np.random.randn(512).astype(np.float32)
            embedding = embedding / np.linalg.norm(embedding)

            feature = FeatureVector(
                video_id=video_id,
                timestamp=float(i),
                embedding=embedding.tolist(),
                modality=Modality.MULTIMODAL,
            )
            features.append(feature)

        db1.store_features(video_id, features)

        # 执行搜索并记录结果
        query_embedding = features[0].embedding
        results_before = db1.search_similar(query_embedding, top_k=10)

        # 保存索引
        db1.save_index()

        # 第二阶段：模拟系统重启，加载索引
        db2 = VectorDatabase(dimension=512, index_type="flat", index_path=temp_index_path)

        # 验证数据完整性
        stats = db2.get_stats()
        assert stats["total_vectors"] == len(features)
        assert stats["num_videos"] == 1

        # 执行相同的搜索
        results_after = db2.search_similar(query_embedding, top_k=10)

        # 验证结果一致性
        assert len(results_before) == len(results_after)
        for r1, r2 in zip(results_before, results_after):
            assert r1.video_id == r2.video_id
            assert abs(r1.similarity - r2.similarity) < 1e-5

    def test_dimension_consistency(self, vector_db):
        """测试不同维度特征的处理"""
        video_id = uuid4()

        # 创建512维特征
        features_512 = []
        for i in range(5):
            embedding = np.random.randn(512).astype(np.float32)
            embedding = embedding / np.linalg.norm(embedding)

            feature = FeatureVector(
                video_id=video_id,
                timestamp=float(i),
                embedding=embedding.tolist(),
                modality=Modality.VISUAL,
            )
            features_512.append(feature)

        # 存储512维特征应该成功
        result = vector_db.store_features(video_id, features_512)
        assert result is True

        # 尝试存储768维特征应该失败
        video_id_2 = uuid4()
        embedding_768 = np.random.randn(768).astype(np.float32)
        embedding_768 = embedding_768 / np.linalg.norm(embedding_768)

        feature_768 = FeatureVector(
            video_id=video_id_2,
            timestamp=0.0,
            embedding=embedding_768.tolist(),
            modality=Modality.TEXT,
        )

        result = vector_db.store_features(video_id_2, [feature_768])
        assert result is False


class TestScalability:
    """测试可扩展性"""

    def test_incremental_storage(self, vector_db):
        """测试增量存储"""
        video_id = uuid4()

        # 分批存储特征
        batch_size = 100
        num_batches = 5

        for batch_idx in range(num_batches):
            features = []
            for i in range(batch_size):
                embedding = np.random.randn(512).astype(np.float32)
                embedding = embedding / np.linalg.norm(embedding)

                feature = FeatureVector(
                    video_id=video_id,
                    timestamp=float(batch_idx * batch_size + i),
                    embedding=embedding.tolist(),
                    modality=Modality.VISUAL,
                )
                features.append(feature)

            result = vector_db.store_features(video_id, features)
            assert result is True

        # 验证总数
        stats = vector_db.get_stats()
        assert stats["total_vectors"] == batch_size * num_batches

    def test_concurrent_video_storage(self, vector_db):
        """测试并发视频存储（模拟）"""
        num_videos = 10
        features_per_video = 50

        video_ids = []
        for _ in range(num_videos):
            video_id = uuid4()
            video_ids.append(video_id)

            features = []
            for i in range(features_per_video):
                embedding = np.random.randn(512).astype(np.float32)
                embedding = embedding / np.linalg.norm(embedding)

                feature = FeatureVector(
                    video_id=video_id,
                    timestamp=float(i),
                    embedding=embedding.tolist(),
                    modality=Modality.MULTIMODAL,
                )
                features.append(feature)

            vector_db.store_features(video_id, features)

        # 验证所有视频都已存储
        stats = vector_db.get_stats()
        assert stats["num_videos"] == num_videos
        assert stats["total_vectors"] == num_videos * features_per_video

        # 验证每个视频都可以独立查询
        for video_id in video_ids:
            features = vector_db.get_video_features(video_id)
            assert len(features) == features_per_video


class TestErrorHandling:
    """测试错误处理"""

    def test_invalid_query_dimension(self, vector_db):
        """测试无效查询维度"""
        # 存储一些特征
        video_id = uuid4()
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

        # 使用错误维度查询
        wrong_query = [0.1] * 256  # 错误维度
        results = vector_db.search_similar(wrong_query, top_k=5)

        # 应该返回空结果而不是崩溃
        assert len(results) == 0

    def test_empty_database_operations(self, vector_db):
        """测试空数据库操作"""
        # 在空数据库上搜索
        query = np.random.randn(512).astype(np.float32)
        query = query / np.linalg.norm(query)

        results = vector_db.search_similar(query.tolist(), top_k=5)
        assert len(results) == 0

        # 查询不存在的视频
        nonexistent_id = uuid4()
        features = vector_db.get_video_features(nonexistent_id)
        assert len(features) == 0

        # 删除不存在的视频
        result = vector_db.delete_video(nonexistent_id)
        assert result is True

    def test_stats_consistency(self, vector_db):
        """测试统计信息一致性"""
        video_ids = [uuid4() for _ in range(3)]

        total_features = 0
        for video_id in video_ids:
            num_features = 10
            features = []
            for i in range(num_features):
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
            total_features += num_features

        # 验证统计信息
        stats = vector_db.get_stats()
        assert stats["total_vectors"] == total_features
        assert stats["num_videos"] == len(video_ids)
        assert stats["metadata_entries"] == total_features

        # 删除一个视频后重新检查
        vector_db.delete_video(video_ids[0])

        stats_after = vector_db.get_stats()
        assert stats_after["num_videos"] == len(video_ids) - 1
        # 注意：FAISS不支持真正删除，所以total_vectors不会减少
        # 但metadata_entries应该减少
        assert stats_after["metadata_entries"] < stats["metadata_entries"]
