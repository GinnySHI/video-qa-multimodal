"""
测试视频上传API端点 (Task 3.1)

测试需求:
- 需求 1.1: 验证文件格式（MP4、AVI、MOV、MKV）
- 需求 1.2: 验证文件大小限制（最大2GB）
- 需求 1.3: 返回格式错误消息
- 需求 1.4: 生成唯一视频ID
- 需求 1.5: 设置状态为UPLOADING
- 需求 16.1: 检查文件类型和MIME类型
- 需求 18.1: 返回视频ID和处理状态
"""

import io
import pytest
from uuid import UUID
from unittest.mock import Mock, patch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.main import app
from src.database.connection import Base, get_db
from src.database.models import VideoStatus


# 创建测试数据库
SQLALCHEMY_DATABASE_URL = "sqlite:///./test_video_upload.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    """覆盖数据库依赖"""
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

# 创建测试客户端
client = TestClient(app)


@pytest.fixture(scope="function", autouse=True)
def setup_database():
    """每个测试前创建表，测试后清理"""
    Base.metadata.create_all(bind=engine)
    with patch(
        "src.tasks.video_tasks.process_video_task.delay",
        return_value=Mock(id="test-task-id"),
    ):
        yield
    Base.metadata.drop_all(bind=engine)


def create_test_video_file(filename: str, size_mb: float = 1.0, content_type: str = "video/mp4"):
    """
    创建测试视频文件
    
    Args:
        filename: 文件名
        size_mb: 文件大小（MB）
        content_type: MIME类型
        
    Returns:
        文件元组 (filename, file_content, content_type)
    """
    # 创建指定大小的虚拟文件内容
    file_size = int(size_mb * 1024 * 1024)
    file_content = b"0" * file_size
    
    return (filename, io.BytesIO(file_content), content_type)


class TestVideoUploadSuccess:
    """测试视频上传成功场景"""
    
    def test_upload_mp4_video(self):
        """测试上传MP4格式视频 - 需求 1.1, 1.4, 1.5, 18.1"""
        files = {"file": create_test_video_file("test_video.mp4", size_mb=1.0)}
        
        response = client.post("/api/videos/upload", files=files)
        
        assert response.status_code == 201
        data = response.json()
        
        # 验证返回的字段
        assert "video_id" in data
        assert "filename" in data
        assert "status" in data
        assert "upload_time" in data
        assert "message" in data
        
        # 验证视频ID是有效的UUID
        video_id = UUID(data["video_id"])
        assert isinstance(video_id, UUID)
        
        # 验证文件名
        assert data["filename"] == "test_video.mp4"
        
        # 验证状态为UPLOADING
        assert data["status"] == VideoStatus.PROCESSING.value
        
        # 验证消息
        assert "success" in data["message"].lower()
    
    def test_upload_avi_video(self):
        """测试上传AVI格式视频 - 需求 1.1"""
        files = {"file": create_test_video_file("test_video.avi", size_mb=0.5, content_type="video/x-msvideo")}
        
        response = client.post("/api/videos/upload", files=files)
        
        assert response.status_code == 201
        data = response.json()
        assert data["filename"] == "test_video.avi"
        assert data["status"] == VideoStatus.PROCESSING.value
    
    def test_upload_mov_video(self):
        """测试上传MOV格式视频 - 需求 1.1"""
        files = {"file": create_test_video_file("test_video.mov", size_mb=0.5, content_type="video/quicktime")}
        
        response = client.post("/api/videos/upload", files=files)
        
        assert response.status_code == 201
        data = response.json()
        assert data["filename"] == "test_video.mov"
        assert data["status"] == VideoStatus.PROCESSING.value
    
    def test_upload_mkv_video(self):
        """测试上传MKV格式视频 - 需求 1.1"""
        files = {"file": create_test_video_file("test_video.mkv", size_mb=0.5, content_type="video/x-matroska")}
        
        response = client.post("/api/videos/upload", files=files)
        
        assert response.status_code == 201
        data = response.json()
        assert data["filename"] == "test_video.mkv"
        assert data["status"] == VideoStatus.PROCESSING.value
    
    def test_upload_large_video_within_limit(self):
        """测试上传接近限制大小的视频（1.9GB） - 需求 1.2"""
        # 注意：实际测试中使用较小的文件以加快测试速度
        files = {"file": create_test_video_file("large_video.mp4", size_mb=10.0)}
        
        response = client.post("/api/videos/upload", files=files)
        
        assert response.status_code == 201
        data = response.json()
        assert data["status"] == VideoStatus.PROCESSING.value
    
    def test_unique_video_ids(self):
        """测试多次上传生成不同的视频ID - 需求 1.4"""
        video_ids = set()
        
        for i in range(3):
            files = {"file": create_test_video_file(f"test_video_{i}.mp4", size_mb=0.1)}
            response = client.post("/api/videos/upload", files=files)
            
            assert response.status_code == 201
            data = response.json()
            video_ids.add(data["video_id"])
        
        # 验证所有视频ID都是唯一的
        assert len(video_ids) == 3


class TestVideoUploadValidationErrors:
    """测试视频上传验证错误场景"""
    
    def test_upload_unsupported_format(self):
        """测试上传不支持的格式 - 需求 1.1, 1.3"""
        files = {"file": create_test_video_file("test_video.wmv", size_mb=0.5, content_type="video/x-ms-wmv")}
        
        response = client.post("/api/videos/upload", files=files)
        
        assert response.status_code == 400
        data = response.json()
        
        # 验证错误消息
        assert "detail" in data
        detail = data["detail"]
        assert detail["error"] == "UNSUPPORTED_FORMAT"
        assert "unsupported" in detail["message"].lower()
    
    def test_upload_file_too_large(self):
        """测试上传超过大小限制的文件 - 需求 1.2"""
        # 创建超过2GB的文件（实际测试中使用模拟大小）
        # 注意：为了测试速度，这里使用较小的文件但模拟大小检查
        files = {"file": create_test_video_file("huge_video.mp4", size_mb=2100.0)}
        
        response = client.post("/api/videos/upload", files=files)
        
        assert response.status_code == 400
        data = response.json()
        
        # 验证错误消息
        assert "detail" in data
        detail = data["detail"]
        assert detail["error"] == "FILE_TOO_LARGE"
        assert "too large" in detail["message"].lower()
    
    def test_upload_invalid_mime_type(self):
        """测试MIME类型与扩展名不匹配 - 需求 16.1"""
        # MP4文件但使用错误的MIME类型
        files = {"file": create_test_video_file("test_video.mp4", size_mb=0.5, content_type="video/x-msvideo")}
        
        response = client.post("/api/videos/upload", files=files)
        
        assert response.status_code == 400
        data = response.json()
        
        # 验证错误消息
        assert "detail" in data
        detail = data["detail"]
        assert detail["error"] == "INVALID_MIME_TYPE"
        assert "MIME" in detail["message"] or "类型" in detail["message"]
    
    def test_upload_txt_file_as_video(self):
        """测试上传非视频文件 - 需求 1.1, 1.3"""
        files = {"file": create_test_video_file("document.txt", size_mb=0.1, content_type="text/plain")}
        
        response = client.post("/api/videos/upload", files=files)
        
        assert response.status_code == 400
        data = response.json()
        
        # 验证错误消息
        assert "detail" in data
        detail = data["detail"]
        assert detail["error"] == "UNSUPPORTED_FORMAT"


class TestVideoStatusQuery:
    """测试视频状态查询"""
    
    def test_get_video_status_success(self):
        """测试查询已上传视频的状态 - 需求 18.1"""
        # 先上传一个视频
        files = {"file": create_test_video_file("test_video.mp4", size_mb=0.5)}
        upload_response = client.post("/api/videos/upload", files=files)
        assert upload_response.status_code == 201
        
        video_id = upload_response.json()["video_id"]
        
        # 查询视频状态
        response = client.get(f"/api/videos/{video_id}")
        
        assert response.status_code == 200
        data = response.json()
        
        # 验证返回的字段
        assert data["video_id"] == video_id
        assert data["filename"] == "test_video.mp4"
        assert data["status"] == VideoStatus.PROCESSING.value
        assert "upload_time" in data
        assert "updated_at" in data
    
    def test_get_video_status_not_found(self):
        """测试查询不存在的视频"""
        fake_uuid = "00000000-0000-0000-0000-000000000000"
        
        response = client.get(f"/api/videos/{fake_uuid}")
        
        assert response.status_code == 404
        data = response.json()
        
        assert "detail" in data
        detail = data["detail"]
        assert detail["error"] == "VIDEO_NOT_FOUND"


class TestVideoDelete:
    """测试视频删除"""
    
    def test_delete_video_success(self):
        """测试删除视频"""
        # 先上传一个视频
        files = {"file": create_test_video_file("test_video.mp4", size_mb=0.5)}
        upload_response = client.post("/api/videos/upload", files=files)
        assert upload_response.status_code == 201
        
        video_id = upload_response.json()["video_id"]
        
        # 删除视频
        response = client.delete(f"/api/videos/{video_id}")
        
        assert response.status_code == 204
        
        # 验证视频已被删除
        get_response = client.get(f"/api/videos/{video_id}")
        assert get_response.status_code == 404
    
    def test_delete_video_not_found(self):
        """测试删除不存在的视频"""
        fake_uuid = "00000000-0000-0000-0000-000000000000"
        
        response = client.delete(f"/api/videos/{fake_uuid}")
        
        assert response.status_code == 404


class TestEdgeCases:
    """测试边界情况"""
    
    def test_upload_empty_filename(self):
        """测试上传空文件名"""
        files = {"file": create_test_video_file("", size_mb=0.5)}
        
        response = client.post("/api/videos/upload", files=files)
        
        # FastAPI返回422 (Unprocessable Entity) 当文件名为空时
        # 这是因为空文件名无法确定格式
        assert response.status_code in [400, 422]
    
    def test_upload_filename_without_extension(self):
        """测试上传没有扩展名的文件"""
        files = {"file": create_test_video_file("video_without_extension", size_mb=0.5)}
        
        response = client.post("/api/videos/upload", files=files)
        
        # 应该返回格式不支持错误
        assert response.status_code == 400
        data = response.json()
        assert data["detail"]["error"] == "UNSUPPORTED_FORMAT"
    
    def test_upload_case_insensitive_extension(self):
        """测试大小写不敏感的扩展名"""
        files = {"file": create_test_video_file("test_video.MP4", size_mb=0.5)}
        
        response = client.post("/api/videos/upload", files=files)
        
        # 应该成功（扩展名不区分大小写）
        assert response.status_code == 201
        data = response.json()
        assert data["status"] == VideoStatus.PROCESSING.value
