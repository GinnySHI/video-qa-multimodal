"""
Checkpoint 4: 验证视频预处理功能

这个测试文件验证完整的视频预处理流程，包括：
- 视频上传
- 视频解码和元数据提取
- 帧提取
- 音频提取
- 字幕提取
- 状态管理
"""

import pytest
from pathlib import Path
from uuid import uuid4
from src.video_preprocessor.preprocessor import VideoPreprocessor
from src.database.crud import VideoCRUD
from src.models.video import VideoStatus


class TestCheckpoint4Verification:
    """验证视频预处理功能的完整性"""

    def test_complete_preprocessing_workflow_with_real_video(self, db_session):
        """测试使用真实视频文件的完整预处理流程"""
        
        # 使用真实测试视频
        video_path = Path("data/videos/12501474_1080_1920_30fps.mp4")
        
        if not video_path.exists():
            pytest.skip(f"测试视频不存在: {video_path}")
        
        # 创建视频记录
        video = VideoCRUD.create(
            db=db_session,
            filename=video_path.name,
            status=VideoStatus.UPLOADING
        )
        
        video_id = video.id
        assert video.status == VideoStatus.UPLOADING
        
        # 执行完整预处理
        preprocessor = VideoPreprocessor()
        
        result = preprocessor.process_video_complete(
            video_id=video_id,
            video_path=str(video_path),
            db=db_session
        )
        
        # 验证结果
        assert result['video_id'] == video_id
        assert result['status'] == VideoStatus.READY
        
        # 验证元数据
        metadata = result['metadata']
        assert metadata['duration'] > 0
        assert metadata['width'] > 0
        assert metadata['height'] > 0
        assert metadata['fps'] > 0
        
        # 验证帧提取
        frames = result['frames']
        assert len(frames) > 0
        for frame in frames:
            assert frame.timestamp >= 0
            assert len(frame.image_data) > 0
        
        # 验证时间戳递增
        for i in range(1, len(frames)):
            assert frames[i].timestamp > frames[i-1].timestamp
        
        # 验证数据库状态
        updated_video = VideoCRUD.get_by_id(db=db_session, video_id=video_id)
        assert updated_video.status == VideoStatus.READY
        assert updated_video.duration == metadata['duration']
        assert updated_video.width == metadata['width']
        assert updated_video.height == metadata['height']
        
        print(f"\n✅ 完整预处理流程验证成功:")
        print(f"  - 视频ID: {video_id}")
        print(f"  - 时长: {metadata['duration']:.2f}秒")
        print(f"  - 分辨率: {metadata['width']}x{metadata['height']}")
        print(f"  - 帧率: {metadata['fps']:.2f} fps")
        print(f"  - 提取帧数: {len(frames)}")
        if result.get('audio'):
            print(f"  - 音频段数: {len(result['audio'].segments)}")
        if result.get('subtitles'):
            print(f"  - 字幕数: {len(result['subtitles'])}")

    def test_video_upload_decode_and_extract_frames(self, db_session):
        """测试视频上传、解码和帧提取的基本流程"""
        
        video_path = Path("data/videos/15310459_3840_2160_24fps.mp4")
        
        if not video_path.exists():
            pytest.skip(f"测试视频不存在: {video_path}")
        
        # 创建视频记录
        video = VideoCRUD.create(
            db=db_session,
            filename=video_path.name,
            status=VideoStatus.UPLOADING
        )
        
        video_id = video.id
        
        # 解码视频
        preprocessor = VideoPreprocessor()
        metadata = preprocessor.decode_video(
            video_id=video_id,
            video_path=str(video_path),
            db=db_session
        )
        
        # 验证元数据
        assert metadata['duration'] > 0
        assert metadata['width'] == 3840  # 4K resolution
        assert metadata['height'] == 2160
        assert metadata['fps'] == 24.0
        
        # 提取帧
        frames = preprocessor.extract_frames(
            video_path=str(video_path),
            duration=metadata['duration']
        )
        
        # 验证帧
        assert len(frames) > 0
        for frame in frames:
            assert frame.timestamp >= 0
            assert len(frame.image_data) > 0
        
        print(f"\n✅ 视频解码和帧提取验证成功:")
        print(f"  - 分辨率: {metadata['width']}x{metadata['height']} (4K)")
        print(f"  - 帧率: {metadata['fps']} fps")
        print(f"  - 提取帧数: {len(frames)}")

    def test_error_handling_with_invalid_video(self, db_session):
        """测试无效视频文件的错误处理"""
        
        # 创建一个无效的视频文件
        invalid_video_path = Path("data/videos/invalid_test.mp4")
        invalid_video_path.parent.mkdir(parents=True, exist_ok=True)
        invalid_video_path.write_text("This is not a video file")
        
        try:
            video = VideoCRUD.create(
                db=db_session,
                filename=invalid_video_path.name,
                status=VideoStatus.UPLOADING
            )
            video_id = video.id
            
            preprocessor = VideoPreprocessor()
            
            # 应该抛出异常
            with pytest.raises(Exception):
                preprocessor.process_video_complete(
                    video_id=video_id,
                    video_path=str(invalid_video_path),
                    db=db_session
                )
            
            # 验证状态更新为FAILED
            video = VideoCRUD.get_by_id(db=db_session, video_id=video_id)
            assert video.status == VideoStatus.FAILED
            assert video.error_message is not None
            
            print(f"\n✅ 错误处理验证成功:")
            print(f"  - 状态: {video.status}")
            print(f"  - 错误信息: {video.error_message}")
        
        finally:
            # 清理测试文件
            if invalid_video_path.exists():
                invalid_video_path.unlink()

    def test_all_video_formats(self, db_session):
        """测试所有支持的视频格式"""
        
        formats = {
            'mp4': 'data/videos/12501474_1080_1920_30fps.mp4',
            'avi': 'data/videos/8370cdf2-a167-4fe4-8776-f563dca1d71d.avi',
            'mov': 'data/videos/090f9a0b-9fb6-4f85-9014-64336d5c2706.mov',
            'mkv': 'data/videos/a1cb6286-629f-4a71-8cef-3df1bcc68543.mkv'
        }
        
        preprocessor = VideoPreprocessor()
        results = {}
        
        for format_name, video_path_str in formats.items():
            video_path = Path(video_path_str)
            
            if not video_path.exists():
                print(f"⚠️  跳过 {format_name}: 文件不存在")
                continue
            
            video = VideoCRUD.create(
                db=db_session,
                filename=video_path.name,
                status=VideoStatus.UPLOADING
            )
            video_id = video.id
            
            try:
                metadata = preprocessor.decode_video(
                    video_id=video_id,
                    video_path=str(video_path),
                    db=db_session
                )
                
                results[format_name] = {
                    'success': True,
                    'duration': metadata['duration'],
                    'resolution': f"{metadata['width']}x{metadata['height']}",
                    'fps': metadata['fps']
                }
            except Exception as e:
                results[format_name] = {
                    'success': False,
                    'error': str(e)
                }
        
        # 验证至少有一个格式成功
        assert any(r['success'] for r in results.values()), "没有任何视频格式成功解码"
        
        print(f"\n✅ 视频格式支持验证:")
        for format_name, result in results.items():
            if result['success']:
                print(f"  - {format_name.upper()}: ✅ {result['resolution']} @ {result['fps']:.1f}fps")
            else:
                print(f"  - {format_name.upper()}: ❌ {result.get('error', 'Unknown error')}")
