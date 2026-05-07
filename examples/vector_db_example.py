"""
向量数据库使用示例

演示如何使用向量数据库模块存储和检索特征向量
"""

import numpy as np
from uuid import uuid4

from src.models.feature import FeatureVector, Modality
from src.vector_db import VectorDatabase


def main():
    print("=" * 60)
    print("向量数据库使用示例")
    print("=" * 60)

    # 1. 初始化向量数据库
    print("\n1. 初始化向量数据库...")
    db = VectorDatabase(
        dimension=512,
        index_type="flat",  # 使用精确搜索
        index_path="data/example_vector_index"
    )
    print(f"   ✓ 数据库已初始化 (维度: {db.dimension}, 类型: {db.index_type})")

    # 2. 创建示例特征向量
    print("\n2. 创建示例特征向量...")
    video_id = uuid4()
    print(f"   视频ID: {video_id}")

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
            metadata={
                "description": f"特征 {i}",
                "window": f"{i*2.0}-{(i+1)*2.0}秒"
            }
        )
        features.append(feature)

    print(f"   ✓ 创建了 {len(features)} 个特征向量")

    # 3. 存储特征向量
    print("\n3. 存储特征向量到数据库...")
    result = db.store_features(video_id, features)
    if result:
        print(f"   ✓ 成功存储 {len(features)} 个特征向量")
    else:
        print("   ✗ 存储失败")
        return

    # 4. 查看数据库统计信息
    print("\n4. 数据库统计信息:")
    stats = db.get_stats()
    for key, value in stats.items():
        print(f"   - {key}: {value}")

    # 5. 相似度检索
    print("\n5. 执行相似度检索...")
    query_embedding = features[0].embedding  # 使用第一个特征作为查询
    print(f"   查询向量: 特征 0 (时间戳: {features[0].timestamp}秒)")

    results = db.search_similar(query_embedding, top_k=5)
    print(f"   ✓ 找到 {len(results)} 个相似结果:")

    for i, result in enumerate(results, 1):
        print(f"      {i}. 时间戳: {result.timestamp:.1f}秒, "
              f"相似度: {result.similarity:.4f}")

    # 6. 查询视频的所有特征
    print("\n6. 查询视频的所有特征...")
    video_features = db.get_video_features(video_id, sort_by_timestamp=True)
    print(f"   ✓ 找到 {len(video_features)} 个特征")
    print(f"   时间戳范围: {video_features[0][0]:.1f}秒 - "
          f"{video_features[-1][0]:.1f}秒")

    # 7. 保存索引
    print("\n7. 保存索引到磁盘...")
    result = db.save_index()
    if result:
        print(f"   ✓ 索引已保存到: {db.index_path}")
    else:
        print("   ✗ 保存失败")

    # 8. 加载索引（模拟系统重启）
    print("\n8. 模拟系统重启，加载索引...")
    db2 = VectorDatabase(
        dimension=512,
        index_type="flat",
        index_path="data/example_vector_index"
    )
    stats2 = db2.get_stats()
    print(f"   ✓ 索引已加载，包含 {stats2['total_vectors']} 个向量")

    # 9. 验证加载后的搜索
    print("\n9. 验证加载后的搜索功能...")
    results2 = db2.search_similar(query_embedding, top_k=5)
    print(f"   ✓ 搜索成功，找到 {len(results2)} 个结果")

    # 验证结果一致性
    if len(results) == len(results2):
        all_match = all(
            abs(r1.similarity - r2.similarity) < 1e-5
            for r1, r2 in zip(results, results2)
        )
        if all_match:
            print("   ✓ 结果与保存前一致")
        else:
            print("   ⚠ 结果存在差异")

    # 10. 删除视频
    print("\n10. 删除视频及其特征...")
    result = db2.delete_video(video_id)
    if result:
        print(f"   ✓ 视频 {video_id} 已删除")

        # 验证删除
        remaining_features = db2.get_video_features(video_id)
        print(f"   ✓ 验证: 剩余特征数 = {len(remaining_features)}")

    print("\n" + "=" * 60)
    print("示例完成！")
    print("=" * 60)


if __name__ == "__main__":
    main()
