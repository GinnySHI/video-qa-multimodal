"""
创建测试视频文件的脚本

使用 OpenCV 创建一个简单的测试视频，包含彩色帧和文本
"""

import cv2
import numpy as np
from pathlib import Path


def create_test_video(
    output_path: str = "data/test_videos/sample.mp4",
    duration_seconds: int = 5,
    fps: int = 30,
    width: int = 1280,
    height: int = 720
):
    """
    创建一个测试视频文件
    
    Args:
        output_path: 输出文件路径
        duration_seconds: 视频时长（秒）
        fps: 帧率
        width: 视频宽度
        height: 视频高度
    """
    # 确保输出目录存在
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    # 定义视频编码器和输出
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(str(output_file), fourcc, fps, (width, height))
    
    total_frames = duration_seconds * fps
    
    print(f"创建测试视频: {output_path}")
    print(f"参数: {width}x{height}, {fps}fps, {duration_seconds}秒")
    
    for frame_num in range(total_frames):
        # 创建一个彩色渐变背景
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        
        # 计算当前时间
        current_time = frame_num / fps
        
        # 创建渐变色背景（随时间变化）
        hue = int((frame_num / total_frames) * 180)
        frame[:, :] = cv2.cvtColor(
            np.full((height, width, 3), [hue, 255, 255], dtype=np.uint8),
            cv2.COLOR_HSV2BGR
        )
        
        # 添加文本信息
        text = f"Frame: {frame_num + 1}/{total_frames}"
        time_text = f"Time: {current_time:.2f}s"
        
        cv2.putText(frame, text, (50, 100), 
                   cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 3)
        cv2.putText(frame, time_text, (50, 200), 
                   cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 3)
        
        # 添加一个移动的圆形
        circle_x = int((frame_num / total_frames) * width)
        circle_y = height // 2
        cv2.circle(frame, (circle_x, circle_y), 50, (0, 255, 0), -1)
        
        # 写入帧
        out.write(frame)
        
        if (frame_num + 1) % fps == 0:
            print(f"  已生成 {(frame_num + 1) // fps} 秒")
    
    # 释放资源
    out.release()
    
    print(f"✓ 视频创建成功: {output_path}")
    print(f"  文件大小: {output_file.stat().st_size / (1024 * 1024):.2f} MB")


def create_multiple_test_videos():
    """创建多个不同格式和大小的测试视频"""
    
    # 创建短视频（5秒）
    create_test_video(
        output_path="data/test_videos/short_video.mp4",
        duration_seconds=5,
        fps=30,
        width=1280,
        height=720
    )
    
    # 创建中等长度视频（10秒）
    create_test_video(
        output_path="data/test_videos/medium_video.mp4",
        duration_seconds=10,
        fps=30,
        width=1920,
        height=1080
    )
    
    # 创建低分辨率视频（用于快速测试）
    create_test_video(
        output_path="data/test_videos/low_res_video.mp4",
        duration_seconds=3,
        fps=24,
        width=640,
        height=480
    )
    
    print("\n所有测试视频创建完成！")


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        # 使用命令行参数
        output_path = sys.argv[1]
        duration = int(sys.argv[2]) if len(sys.argv) > 2 else 5
        create_test_video(output_path, duration)
    else:
        # 创建默认的测试视频集
        create_multiple_test_videos()
