"""
辅助工具函数
"""

import numpy as np
from typing import List


def normalize_vector(vector: List[float]) -> List[float]:
    """
    L2归一化向量
    
    Args:
        vector: 输入向量
        
    Returns:
        归一化后的向量
    """
    vec_array = np.array(vector)
    norm = np.linalg.norm(vec_array)
    
    if norm < 1e-10:
        return vector
    
    normalized = vec_array / norm
    return normalized.tolist()


def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """
    计算余弦相似度
    
    Args:
        vec1: 向量1
        vec2: 向量2
        
    Returns:
        相似度分数 [0, 1]
    """
    if len(vec1) != len(vec2):
        raise ValueError("向量维度必须相同")
    
    v1 = np.array(vec1)
    v2 = np.array(vec2)
    
    # 计算点积
    dot_product = np.dot(v1, v2)
    
    # 计算范数
    norm1 = np.linalg.norm(v1)
    norm2 = np.linalg.norm(v2)
    
    if norm1 < 1e-10 or norm2 < 1e-10:
        return 0.0
    
    # 余弦相似度
    similarity = dot_product / (norm1 * norm2)
    
    # 确保在[0, 1]范围内
    return float(max(0.0, min(1.0, similarity)))
