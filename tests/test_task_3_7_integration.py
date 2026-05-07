"""
集成测试任务 3.7: 使用真实测试视频验证完整的视频处理工作流程
"""

import pytest
from pathlib import Path
from uuid import uuid4

from src.video_preprocessor.preprocessor import VideoPreprocessor, VideoDecodingError
from src.database.models import VideoStatus
from src.database.crud import VideoCRUD
from src.database.connection import get_db


@pytest.fixture
def test_video_path():
    """获取测试视频路径"""
    video_path = Path("data/test_videos/test_video.mp4")
    if not video_path.exists():
        pytest.skip(f"测试视频不存在: {video_path}")
    return str(video_path)


@pytest.fixture
def db_session():
    """创建数据库会话"""
    db = next(get_db())
    try:
        yield db
    finally:
        db.close()


class TestProcessVideoCompleteIntegration:
    """集成测试：完整视频处理工作流程"""
    
    def test_process_complete_video_with_audio(
        self, test_video_path, db_session
    ):
        """测试处理包含音频的真实视频"""
        
        # 创建视频记录
        video = VideoCRUD.create(
            db=db_session,
            filename="test_video.mp4",
            status=VideoStatus.UPLOADING
        )
        
        # 初始化预处理器
        preprocessor = VideoPreprocessor()
        
        try:
            # 执行完整处理
            result = preprocessor.process_video_complete(
                video_id=video.id,
                video_path=test_video_path,
                db=db_session
            )
            
            # 验证返回结果
            assert result['video_id'] == str(video.id)
            assert result['status'] == VideoStatus.READY.value
            
            # 验证元数据
            metadata = result['metadata']
            assert metadata['duration'] > 0
            assert metadata['width'] > 0
            assert metadata['height'] > 0
            assert metadata['fps'] > 0
            
            # 验证帧提取
            frames = result['frames']
            assert len(frames) > 0
            
            # 验证帧时间戳递增
            for i in range(1, len(frames)):
                assert frames[i].timestamp > frames[i-1].timestamp
            
            # 验证每个帧都有图像数据
            for frame in frames:
                assert frame.image_data is not None
                assert len(frame.image_data) > 0
            
            # 验证音频（如果有）
            if metadata['has_audio']:
                audio = result['audio']
                assert audio is not None
                assert audio.sample_rate > 0
                assert len(audio.audio_segments) > 0
            
            # 验证数据库状态
            updated_video = VideoCRUD.get_by_id(db_session, video.id)
            assert updated_video.status == VideoStatus.READY
            assert updated_video.duration == metadata['duration']
            assert updated_video.width == metadata['width']
            assert updated_video.height == metadata['height']
            
            print(f"\n✓ 成功处理视频:")
            print(f"  - 视频ID: {video.id}")
            print(f"  - 时长: {metadata['duration']}秒")
            print(f"  - 分辨率: {metadata['width']}x{metadata['height']}")
            print(f"  - 帧率: {metadata['fps']} fps")
            print(f"  - 提取帧数: {len(frames)}")
            if metadata['has_audio']:
                print(f"  - 音频片段数: {len(audio.audio_segments)}")
            print(f"  - 字幕数: {len(result['subtitles'])}")
            
        finally:
            # 清理：删除测试视频记录
            VideoCRUD.delete(db_session, video.id)
    
    def test_process_video_status_transitions(
        self, test_video_path, db_session
    ):
        """测试视频处理过程中的状态转换"""
        
        # 创建视频记录
        video = VideoCRUD.create(
            db=db_session,
            filename="test_video.mp4",
            status=VideoStatus.UPLOADING
        )
        
        initial_status = video.status
        assert initial_status == VideoStatus.UPLOADING
        
        preprocessor = VideoPreprocessor()
        
        try:
            # 执行处理
            result = preprocessor.process_video_complete(
                video_id=video.id,
                video_path=test_video_path,
                db=db_session
            )
            
            # 验证最终状态
            final_video = VideoCRUD.get_by_id(db_session, video.id)
            assert final_video.status == VideoStatus.READY
            assert final_video.error_message is None
            
            print(f"\n✓ 状态转换验证:")
            print(f"  - 初始状态: {initial_status.value}")
            print(f"  - 最终状态: {final_video.status.value}")
            
        finally:
            VideoCRUD.delete(db_session, video.id)
    
    def test_process_invalid_video_file(self, db_session):
        """测试处理无效视频文件时的错误处理"""
        
        # 创建视频记录
        video = VideoCRUD.create(
            db=db_session,
            filename="invalid_video.mp4",
            status=VideoStatus.UPLOADING
        )
        
        preprocessor = VideoPreprocessor()
        
        try:
            # 尝试处理不存在的文件
            with pytest.raises(VideoDecodingError):
                preprocessor.process_video_complete(
                    video_id=video.id,
                    video_path="/path/to/nonexistent/video.mp4",
                    db=db_session
                )
            
            # 验证状态更新为FAILED
            failed_video = VideoCRUD.get_by_id(db_session, video.id)
            assert failed_video.status == VideoStatus.FAILED
            assert failed_video.error_message is not None
            
            print(f"\n✓ 错误处理验证:")
            print(f"  - 最终状态: {failed_video.status.value}")
            print(f"  - 错误信息: {failed_video.error_message}")
            
        finally:
            VideoCRUD.delete(db_session, video.id)


class TestProcessVideoCompletePerformance:
    """性能测试：验证处理时间"""
    
    def test_processing_time(self, test_video_path, db_session):
        """测试视频处理时间（应该在合理范围内）"""
        import time
        
        video = VideoCRUD.create(
            db=db_session,
            filename="test_video.mp4",
            status=VideoStatus.UPLOADING
        )
        
        preprocessor = VideoPreprocessor()
        
        try:
            start_time = time.time()
            
            result = preprocessor.process_video_complete(
                video_id=video.id,
                video_path=test_video_path,
                db=db_session
            )
            
            end_time = time.time()
            processing_time = end_time - start_time
            
            # 验证处理时间合理（根据视频时长调整）
            video_duration = result['metadata']['duration']
            
            print(f"\n✓ 性能测试:")
            print(f"  - 视频时长: {video_duration}秒")
            print(f"  - 处理时间: {processing_time:.2f}秒")
            print(f"  - 处理速度: {video_duration/processing_time:.2f}x 实时")
            
            # 对于短视频，处理时间应该在合理范围内
            # 这个阈值可以根据实际情况调整
            if video_duration < 60:
                assert processing_time < 120, f"处理时间过长: {processing_time}秒"
            
        finally:
            VideoCRUD.delete(db_session, video.id)
