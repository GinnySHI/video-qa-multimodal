"""
问答模块使用示例 - Task 8

演示如何使用问答处理模块进行视频问答
"""

import sys
from pathlib import Path
from uuid import uuid4

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.qa_module.qa_processor import QuestionAnsweringModule
from src.vector_db.database import VectorDatabase
from src.models.question import VideoSegment
from src.database.models import VideoStatus
from unittest.mock import Mock


def example_1_question_validation():
    """示例1: 问题验证"""
    print("=" * 60)
    print("示例1: 问题验证")
    print("=" * 60)

    # 创建QA模块实例
    mock_vector_db = Mock(spec=VectorDatabase)
    qa_module = QuestionAnsweringModule(vector_db=mock_vector_db)

    # 测试有效问题
    valid_questions = [
        "视频中的主角在做什么？",
        "这段视频讲述了什么故事？",
        "What is happening in the video?",
    ]

    print("\n有效问题:")
    for question in valid_questions:
        is_valid, error = qa_module.validate_question(question)
        print(f"  ✓ '{question}' - 有效: {is_valid}")

    # 测试无效问题
    invalid_questions = [
        ("太短", "长度不足"),
        ("", "空问题"),
        ("问题" * 300, "长度超限"),
        ("SELECT * FROM videos; --", "SQL注入"),
        ("<script>alert('XSS')</script>", "XSS攻击"),
    ]

    print("\n无效问题:")
    for question, reason in invalid_questions:
        is_valid, error = qa_module.validate_question(question)
        display_question = question[:30] + "..." if len(question) > 30 else question
        print(f"  ✗ '{display_question}' - {reason}")
        print(f"    错误: {error}")


def example_2_question_encoding():
    """示例2: 问题编码"""
    print("\n" + "=" * 60)
    print("示例2: 问题编码")
    print("=" * 60)

    # 创建QA模块实例
    mock_vector_db = Mock(spec=VectorDatabase)
    qa_module = QuestionAnsweringModule(vector_db=mock_vector_db)

    questions = [
        "视频中的主角在做什么？",
        "这段视频的主题是什么？",
        "视频中出现了哪些人物？",
    ]

    print("\n编码问题为768维向量:")
    for question in questions:
        embedding = qa_module.encode_question(question)
        print(f"\n问题: {question}")
        print(f"  向量维度: {len(embedding)}")
        print(f"  向量范数: {sum(x**2 for x in embedding)**0.5:.6f}")
        print(f"  前5个值: {embedding[:5]}")


def example_3_segment_retrieval():
    """示例3: 相关片段检索"""
    print("\n" + "=" * 60)
    print("示例3: 相关片段检索")
    print("=" * 60)

    # 创建Mock向量数据库
    mock_vector_db = Mock(spec=VectorDatabase)

    # Mock搜索结果
    from src.vector_db.database import SearchResult

    video_id = uuid4()
    mock_results = [
        SearchResult(
            video_id=video_id, timestamp=10.0, similarity=0.95, feature=None
        ),
        SearchResult(
            video_id=video_id, timestamp=25.0, similarity=0.88, feature=None
        ),
        SearchResult(
            video_id=video_id, timestamp=45.0, similarity=0.82, feature=None
        ),
    ]
    mock_vector_db.search_similar.return_value = mock_results

    # 创建QA模块
    qa_module = QuestionAnsweringModule(vector_db=mock_vector_db)

    # Mock数据库会话和视频
    mock_db_session = Mock()
    mock_video = Mock()
    mock_video.id = video_id
    mock_video.duration = 120.0
    mock_video.status = VideoStatus.READY

    # Mock VideoCRUD
    from unittest.mock import patch

    with patch("src.qa_module.qa_processor.VideoCRUD") as mock_crud:
        mock_crud.get_by_id.return_value = mock_video

        # 编码问题
        question = "视频中的主角在做什么？"
        question_embedding = qa_module.encode_question(question)

        # 检索相关片段
        segments = qa_module.retrieve_relevant_segments(
            question_embedding=question_embedding,
            video_id=video_id,
            db_session=mock_db_session,
            top_k=5,
            context_window=2.0,
        )

    print(f"\n问题: {question}")
    print(f"检索到 {len(segments)} 个相关片段:\n")

    for i, segment in enumerate(segments, 1):
        print(f"片段 {i}:")
        print(f"  时间范围: {segment.start_time:.1f}s - {segment.end_time:.1f}s")
        print(f"  相关度: {segment.relevance_score:.2f}")
        print()


def example_4_prompt_construction():
    """示例4: 提示词构建"""
    print("=" * 60)
    print("示例4: 提示词构建")
    print("=" * 60)

    # 创建QA模块实例
    mock_vector_db = Mock(spec=VectorDatabase)
    qa_module = QuestionAnsweringModule(vector_db=mock_vector_db)

    # 创建示例片段
    video_id = uuid4()
    segments = [
        VideoSegment(
            video_id=video_id,
            start_time=10.0,
            end_time=14.0,
            transcript="主角在公园里跑步，享受清晨的阳光。",
            relevance_score=0.95,
        ),
        VideoSegment(
            video_id=video_id,
            start_time=25.0,
            end_time=29.0,
            transcript="主角停下来休息，喝了一口水。",
            relevance_score=0.88,
        ),
    ]

    # 构建中文提示词
    question_zh = "视频中的主角在做什么？"
    prompt_zh = qa_module.construct_prompt(question_zh, segments, language="zh")

    print("\n中文提示词:")
    print("-" * 60)
    print(prompt_zh)

    # 构建英文提示词
    segments_en = [
        VideoSegment(
            video_id=video_id,
            start_time=10.0,
            end_time=14.0,
            transcript="The protagonist is running in the park, enjoying the morning sunshine.",
            relevance_score=0.95,
        ),
    ]

    question_en = "What is the protagonist doing in the video?"
    prompt_en = qa_module.construct_prompt(question_en, segments_en, language="en")

    print("\n英文提示词:")
    print("-" * 60)
    print(prompt_en)


def example_5_answer_generation():
    """示例5: 答案生成"""
    print("\n" + "=" * 60)
    print("示例5: 答案生成")
    print("=" * 60)

    # 创建QA模块实例
    mock_vector_db = Mock(spec=VectorDatabase)
    qa_module = QuestionAnsweringModule(vector_db=mock_vector_db)

    # 场景1: 有相关片段
    print("\n场景1: 有相关片段")
    print("-" * 60)

    video_id = uuid4()
    segments_with_content = [
        VideoSegment(
            video_id=video_id,
            start_time=10.0,
            end_time=14.0,
            transcript="主角在公园里跑步，享受清晨的阳光。",
            relevance_score=0.95,
        ),
        VideoSegment(
            video_id=video_id,
            start_time=25.0,
            end_time=29.0,
            transcript="主角停下来休息，喝了一口水。",
            relevance_score=0.88,
        ),
    ]

    question = "视频中的主角在做什么？"
    answer = qa_module.generate_answer(question, segments_with_content, language="zh")

    print(f"问题: {question}")
    print(f"答案: {answer.text}")
    print(f"置信度: {answer.confidence:.2f}")
    print(f"相关片段数: {len(answer.relevant_segments)}")
    print(f"推理过程: {answer.reasoning}")

    # 场景2: 无相关片段
    print("\n场景2: 无相关片段")
    print("-" * 60)

    question_no_match = "视频中有外星人吗？"
    answer_no_match = qa_module.generate_answer(
        question_no_match, [], language="zh"
    )

    print(f"问题: {question_no_match}")
    print(f"答案: {answer_no_match.text}")
    print(f"置信度: {answer_no_match.confidence:.2f}")
    print(f"相关片段数: {len(answer_no_match.relevant_segments)}")


def example_6_complete_workflow():
    """示例6: 完整问答流程"""
    print("\n" + "=" * 60)
    print("示例6: 完整问答流程")
    print("=" * 60)

    # 创建Mock向量数据库
    mock_vector_db = Mock(spec=VectorDatabase)

    # Mock搜索结果
    from src.vector_db.database import SearchResult

    video_id = uuid4()
    mock_results = [
        SearchResult(
            video_id=video_id, timestamp=10.0, similarity=0.95, feature=None
        ),
        SearchResult(
            video_id=video_id, timestamp=25.0, similarity=0.88, feature=None
        ),
    ]
    mock_vector_db.search_similar.return_value = mock_results

    # 创建QA模块
    qa_module = QuestionAnsweringModule(vector_db=mock_vector_db)

    # Mock数据库会话和视频
    mock_db_session = Mock()
    mock_video = Mock()
    mock_video.id = video_id
    mock_video.duration = 120.0
    mock_video.status = VideoStatus.READY

    # Mock VideoCRUD
    from unittest.mock import patch

    with patch("src.qa_module.qa_processor.VideoCRUD") as mock_crud:
        mock_crud.get_by_id.return_value = mock_video

        # 执行完整问答流程
        question = "视频中的主角在做什么？"
        print(f"\n问题: {question}")
        print("\n执行步骤:")
        print("  1. 验证问题...")
        print("  2. 检查视频状态...")
        print("  3. 编码问题...")
        print("  4. 检索相关片段...")
        print("  5. 生成答案...")

        try:
            answer = qa_module.answer_question(
                question=question, video_id=video_id, db_session=mock_db_session
            )

            print("\n结果:")
            print(f"  答案: {answer.text}")
            print(f"  置信度: {answer.confidence:.2f}")
            print(f"  相关片段数: {len(answer.relevant_segments)}")

            if answer.relevant_segments:
                print("\n  相关片段:")
                for i, seg in enumerate(answer.relevant_segments, 1):
                    print(
                        f"    {i}. 时间: {seg.start_time:.1f}s-{seg.end_time:.1f}s, "
                        f"相关度: {seg.relevance_score:.2f}"
                    )

        except Exception as e:
            print(f"\n错误: {e}")


def main():
    """运行所有示例"""
    print("\n" + "=" * 60)
    print("问答模块使用示例")
    print("=" * 60)

    try:
        example_1_question_validation()
        example_2_question_encoding()
        example_3_segment_retrieval()
        example_4_prompt_construction()
        example_5_answer_generation()
        example_6_complete_workflow()

        print("\n" + "=" * 60)
        print("所有示例执行完成!")
        print("=" * 60)

    except Exception as e:
        print(f"\n错误: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
