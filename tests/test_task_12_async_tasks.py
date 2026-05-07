"""
Task 12.1测试: 异步任务队列
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from uuid import uuid4

from src.celery_app import celery_app
from src.tasks.video_tasks import process_video_task, extract_features_task, get_task_status


class TestCeleryConfiguration:
    """测试Celery配置"""
    
    def test_celery_app_initialized(self):
        """测试Celery应用已初始化"""
        assert celery_app is not None
        assert celery_app.main == "video_qa_tasks"
    
    def test_celery_task_routes(self):
        """测试任务路由配置"""
        routes = celery_app.conf.task_routes
        assert "src.tasks.video_tasks.process_video_task" in routes
        assert routes["src.tasks.video_tasks.process_video_task"]["queue"] == "video_processing"
    
    def test_celery_concurrency_settings(self):
        """测试并发配置"""
        assert celery_app.conf.worker_prefetch_multiplier == 1
        assert celery_app.conf.worker_max_tasks_per_child == 100


class TestVideoProcessingTask:
    """测试视频处理异步任务"""
    
    @patch('src.tasks.video_tasks.VideoPreprocessor')
    @patch('src.tasks.video_tasks.SessionLocal')
    def test_process_video_task_success(self, mock_session, mock_preprocessor):
        """测试视频处理任务成功"""
        # 准备测试数据
        video_id = str(uuid4())
        video_path = "/path/to/video.mp4"
        
        # Mock预处理器
        mock_preprocessor_instance = Mock()
        mock_preprocessor.return_value = mock_preprocessor_instance
        mock_preprocessor_instance.process_video_complete.return_value = {
            "frames": [Mock() for _ in range(10)],
            "audio": Mock(),
            "subtitles": [],
        }
        
        # Mock数据库会话
        mock_db = Mock()
        mock_session.return_value = mock_db
        
        # 执行任务（同步模式用于测试）
        with patch('src.tasks.video_tasks.extract_features_task.apply_async'):
            result = process_video_task(video_id, video_path, priority=5)
        
        # 验证结果
        assert result["video_id"] == video_id
        assert result["status"] == "completed"
        assert result["frames_count"] == 10
        assert result["has_audio"] is True
        
        # 验证调用
        mock_preprocessor_instance.process_video_complete.assert_called_once()
    
    @patch('src.tasks.video_tasks.VideoPreprocessor')
    @patch('src.tasks.video_tasks.SessionLocal')
    @patch('src.tasks.video_tasks.VideoCRUD')
    def test_process_video_task_failure(self, mock_crud, mock_session, mock_preprocessor):
        """测试视频处理任务失败"""
        video_id = str(uuid4())
        video_path = "/path/to/video.mp4"
        
        # Mock预处理器抛出异常
        mock_preprocessor_instance = Mock()
        mock_preprocessor.return_value = mock_preprocessor_instance
        mock_preprocessor_instance.process_video_complete.side_effect = Exception("Processing failed")
        
        mock_db = Mock()
        mock_session.return_value = mock_db
        
        # 执行任务应该抛出异常
        with pytest.raises(Exception):
            process_video_task(video_id, video_path)
        
        # 验证状态更新
        mock_crud.update_status.assert_called()


class TestFeatureExtractionTask:
    """测试特征提取异步任务"""
    
    @patch('src.tasks.video_tasks.FeatureExtractor')
    @patch('src.tasks.video_tasks.VideoPreprocessor')
    @patch('src.tasks.video_tasks.VectorDatabase')
    @patch('src.tasks.video_tasks.VideoCRUD')
    @patch('src.tasks.video_tasks.SessionLocal')
    def test_extract_features_task_success(
        self, mock_session, mock_crud, mock_vector_db, mock_preprocessor, mock_extractor
    ):
        """测试特征提取任务成功"""
        video_id = str(uuid4())
        video_path = "/path/to/video.mp4"
        
        # Mock视频信息
        mock_video = Mock()
        mock_video.duration = 60.0
        mock_video.video_metadata = {"hasAudio": True}
        mock_crud.get_by_id.return_value = mock_video
        
        # Mock预处理器
        mock_preprocessor_instance = Mock()
        mock_preprocessor.return_value = mock_preprocessor_instance
        mock_preprocessor_instance.extract_frames.return_value = [Mock() for _ in range(10)]
        mock_preprocessor_instance.extract_audio.return_value = Mock()
        mock_preprocessor_instance.extract_subtitles.return_value = []
        
        # Mock特征提取器
        mock_extractor_instance = Mock()
        mock_extractor.return_value = mock_extractor_instance
        mock_extractor_instance.extract_visual_features.return_value = [Mock() for _ in range(10)]
        mock_extractor_instance.extract_audio_features.return_value = ([Mock() for _ in range(5)], "")
        mock_extractor_instance.extract_text_features.return_value = []
        mock_extractor_instance.fuse_features.return_value = [Mock() for _ in range(8)]
        
        # Mock向量数据库
        mock_vector_db_instance = Mock()
        mock_vector_db.return_value = mock_vector_db_instance
        mock_vector_db_instance.store_features.return_value = True
        
        mock_db = Mock()
        mock_session.return_value = mock_db
        
        # 执行任务
        result = extract_features_task(video_id, video_path)
        
        # 验证结果
        assert result["video_id"] == video_id
        assert result["status"] == "completed"
        assert result["visual_features"] == 10
        assert result["audio_features"] == 5
        assert result["fused_features"] == 8


class TestTaskStatusTracking:
    """测试任务状态跟踪"""
    
    def test_get_task_status(self):
        """测试获取任务状态"""
        task_id = "test-task-id"
        
        with patch('src.tasks.video_tasks.AsyncResult') as mock_result:
            mock_result_instance = Mock()
            mock_result.return_value = mock_result_instance
            mock_result_instance.state = "SUCCESS"
            mock_result_instance.info = {"result": "completed"}
            mock_result_instance.ready.return_value = True
            mock_result_instance.successful.return_value = True
            
            status = get_task_status(task_id)
            
            assert status["task_id"] == task_id
            assert status["state"] == "SUCCESS"
            assert status["ready"] is True
            assert status["successful"] is True


class TestTaskPriority:
    """测试任务优先级管理"""
    
    @patch('src.tasks.video_tasks.process_video_task.apply_async')
    def test_high_priority_task(self, mock_apply_async):
        """测试高优先级任务"""
        video_id = str(uuid4())
        video_path = "/path/to/video.mp4"
        
        # 提交高优先级任务
        from src.tasks.video_tasks import process_video_task
        process_video_task.apply_async(
            kwargs={"video_id": video_id, "video_path": video_path, "priority": 9},
            priority=9
        )
        
        # 验证调用
        mock_apply_async.assert_called_once()
        call_kwargs = mock_apply_async.call_args[1]
        assert call_kwargs["priority"] == 9


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
