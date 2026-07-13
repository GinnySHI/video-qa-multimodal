"""
视频预处理器实现
"""

import logging
from pathlib import Path
from typing import Dict, Any, Optional, List
from uuid import UUID

import cv2
import numpy as np
import ffmpeg
from sqlalchemy.orm import Session

from src.database.crud import VideoCRUD
from src.database.models import VideoStatus
from src.models.preprocessing import Frame


logger = logging.getLogger(__name__)


class VideoDecodingError(Exception):
    """视频解码错误"""
    pass


class VideoPreprocessor:
    """视频预处理模块 - 负责视频解码、帧提取、音频和字幕提取"""
    
    def __init__(self):
        """初始化视频预处理器"""
        pass
    
    def extract_metadata(self, video_path: str) -> Dict[str, Any]:
        """
        使用FFmpeg提取视频元数据
        
        Args:
            video_path: 视频文件路径
            
        Returns:
            包含元数据的字典，包括：
            - duration: 时长（秒）
            - width: 分辨率宽度
            - height: 分辨率高度
            - fps: 帧率
            - codec: 编码格式
            - bitrate: 比特率
            - has_audio: 是否包含音频
            
        Raises:
            VideoDecodingError: 视频解码失败时抛出
        """
        try:
            # 使用ffmpeg.probe获取视频信息
            probe = ffmpeg.probe(video_path)
            
            # 提取视频流信息
            video_stream = None
            audio_stream = None
            
            for stream in probe.get('streams', []):
                if stream['codec_type'] == 'video' and video_stream is None:
                    video_stream = stream
                elif stream['codec_type'] == 'audio' and audio_stream is None:
                    audio_stream = stream
            
            if not video_stream:
                raise VideoDecodingError("未找到视频流")
            
            # 提取元数据
            metadata = {
                'duration': float(probe['format'].get('duration', 0)),
                'width': int(video_stream.get('width', 0)),
                'height': int(video_stream.get('height', 0)),
                'codec': video_stream.get('codec_name', 'unknown'),
                'bitrate': int(probe['format'].get('bit_rate', 0)),
                'has_audio': audio_stream is not None,
            }
            
            # 计算帧率
            fps_str = video_stream.get('r_frame_rate', '0/1')
            if '/' in fps_str:
                num, den = map(int, fps_str.split('/'))
                metadata['fps'] = float(num) / float(den) if den != 0 else 0.0
            else:
                metadata['fps'] = float(fps_str)
            
            logger.info(f"成功提取视频元数据: {video_path}")
            return metadata
            
        except ffmpeg.Error as e:
            error_msg = f"FFmpeg解码失败: {e.stderr.decode() if e.stderr else str(e)}"
            logger.error(error_msg)
            raise VideoDecodingError(error_msg)
        except Exception as e:
            error_msg = f"提取元数据时发生错误: {str(e)}"
            logger.error(error_msg)
            raise VideoDecodingError(error_msg)
    
    def decode_video(
        self,
        video_id: UUID,
        video_path: str,
        db: Session
    ) -> Dict[str, Any]:
        """
        解码视频并提取元数据
        
        此方法执行以下操作：
        1. 更新视频状态为PROCESSING
        2. 使用FFmpeg提取视频元数据
        3. 更新数据库中的视频信息
        4. 如果失败，将状态设置为FAILED并记录错误
        
        Args:
            video_id: 视频ID
            video_path: 视频文件路径
            db: 数据库会话
            
        Returns:
            包含元数据的字典
            
        Raises:
            VideoDecodingError: 视频解码失败时抛出
        """
        try:
            # 步骤 1: 更新视频状态为PROCESSING
            logger.info(f"开始处理视频 {video_id}")
            video = VideoCRUD.update_status(
                db=db,
                video_id=video_id,
                status=VideoStatus.PROCESSING
            )
            
            if not video:
                raise VideoDecodingError(f"视频 {video_id} 不存在")
            
            # 步骤 2: 提取元数据
            metadata = self.extract_metadata(video_path)
            
            # 步骤 3: 更新数据库中的视频信息
            VideoCRUD.update(
                db=db,
                video_id=video_id,
                duration=metadata['duration'],
                width=metadata['width'],
                height=metadata['height'],
                format=metadata['codec'],
                video_metadata={
                    'fps': metadata['fps'],
                    'codec': metadata['codec'],
                    'bitrate': metadata['bitrate'],
                    'hasAudio': metadata['has_audio'],
                    'hasSubtitles': False,  # 将在后续任务中实现字幕检测
                }
            )
            
            logger.info(f"视频 {video_id} 解码成功")
            return metadata
            
        except VideoDecodingError as e:
            # 步骤 4: 处理解码失败
            error_message = f"视频解码失败: {str(e)}"
            logger.error(f"视频 {video_id} 解码失败: {str(e)}")
            
            VideoCRUD.update_status(
                db=db,
                video_id=video_id,
                status=VideoStatus.FAILED,
                error_message=error_message
            )
            
            raise
        except Exception as e:
            # 处理其他未预期的错误
            error_message = f"处理视频时发生未知错误: {str(e)}"
            logger.error(f"视频 {video_id} 处理失败: {str(e)}")
            
            VideoCRUD.update_status(
                db=db,
                video_id=video_id,
                status=VideoStatus.FAILED,
                error_message=error_message
            )
            
            raise VideoDecodingError(error_message)
    def calculate_adaptive_fps(self, duration: float, max_frames: int = 1000) -> float:
        """
        根据视频时长计算自适应帧率

        策略：
        - 短视频（<30秒）：1 fps
        - 中等视频（30-120秒）：0.5 fps
        - 长视频（>120秒）：动态调整以不超过max_frames

        Args:
            duration: 视频时长（秒）
            max_frames: 最大帧数限制

        Returns:
            自适应帧率（fps）
        """
        if duration <= 0:
            return 1.0

        # 短视频：1 fps
        if duration < 30:
            return 1.0

        # 中等视频：0.5 fps
        if duration < 120:
            return 0.5

        # 长视频：动态调整以不超过max_frames
        # 计算需要的fps以达到max_frames
        target_fps = max_frames / duration

        # 确保fps不低于0.1（每10秒一帧）
        return max(0.1, min(target_fps, 1.0))

    def extract_frames(
        self,
        video_path: str,
        duration: float,
        max_frames: int = 1000,
        progress_callback=None,
    ) -> list:
        """
        从视频中提取关键帧

        此方法执行以下操作：
        1. 计算自适应帧率
        2. 按时间戳提取帧
        3. 确保帧按时间戳严格递增排序
        4. 返回Frame对象列表

        Args:
            video_path: 视频文件路径
            duration: 视频时长（秒）
            max_frames: 最大帧数限制
            progress_callback: 可选，callable(done, total)，每提取若干帧调用一次

        Returns:
            Frame对象列表，按时间戳递增排序

        Raises:
            VideoDecodingError: 帧提取失败时抛出
        """
        from src.models.preprocessing import Frame
        import numpy as np
        import cv2

        try:
            # 步骤 1: 计算自适应帧率
            fps = self.calculate_adaptive_fps(duration, max_frames)
            logger.info(f"使用自适应帧率: {fps} fps (视频时长: {duration}秒)")

            # 步骤 2: 打开视频文件
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                raise VideoDecodingError(f"无法打开视频文件: {video_path}")

            # 获取视频原始帧率
            video_fps = cap.get(cv2.CAP_PROP_FPS)
            if video_fps <= 0:
                video_fps = 30.0  # 默认帧率

            # 步骤 3: 计算需要提取的时间戳
            interval = 1.0 / fps  # 提取间隔（秒）
            timestamps = []
            current_time = 0.0

            while current_time < duration:
                timestamps.append(current_time)
                current_time += interval

                # 确保不超过最大帧数
                if len(timestamps) >= max_frames:
                    break

            logger.info(f"计划提取 {len(timestamps)} 帧")

            # 步骤 4: 按时间戳提取帧
            frames = []
            total = len(timestamps)
            _cb_interval = max(1, total // 20)  # 每 5% 回调一次

            for frame_index, timestamp in enumerate(timestamps):
                # 设置视频位置到指定时间戳
                cap.set(cv2.CAP_PROP_POS_MSEC, timestamp * 1000)

                # 读取帧
                ret, frame_data = cap.read()

                if not ret:
                    logger.warning(f"无法读取时间戳 {timestamp}秒 的帧，跳过")
                    continue

                # 将帧编码为JPEG格式的字节数组
                success, buffer = cv2.imencode('.jpg', frame_data)
                if not success:
                    logger.warning(f"无法编码时间戳 {timestamp}秒 的帧，跳过")
                    continue

                if progress_callback and frame_index % _cb_interval == 0:
                    try:
                        progress_callback(frame_index, total)
                    except Exception:
                        pass

                image_bytes = buffer.tobytes()

                # 创建Frame对象
                frame = Frame(
                    timestamp=timestamp,
                    image_data=image_bytes,
                    frame_index=frame_index
                )

                frames.append(frame)

            # 释放视频资源
            cap.release()

            # 步骤 5: 确保帧按时间戳严格递增排序
            # 由于我们按顺序提取，帧应该已经排序，但为了确保正确性，我们验证
            for i in range(1, len(frames)):
                if frames[i].timestamp <= frames[i-1].timestamp:
                    raise VideoDecodingError(
                        f"帧时间戳顺序错误: 帧{i-1}={frames[i-1].timestamp}, "
                        f"帧{i}={frames[i].timestamp}"
                    )

            logger.info(f"成功提取 {len(frames)} 帧")

            if len(frames) == 0:
                raise VideoDecodingError("未能提取任何帧")

            return frames

        except cv2.error as e:
            error_msg = f"OpenCV错误: {str(e)}"
            logger.error(error_msg)
            raise VideoDecodingError(error_msg)
        except Exception as e:
            if isinstance(e, VideoDecodingError):
                raise
            error_msg = f"提取帧时发生错误: {str(e)}"
            logger.error(error_msg)
            raise VideoDecodingError(error_msg)
        finally:
            # 确保释放资源
            if 'cap' in locals() and cap is not None:
                cap.release()
    
    def calculate_adaptive_fps(self, duration: float, max_frames: int = 1000) -> float:
        """
        根据视频时长计算自适应帧率
        
        策略：
        - 短视频（<30秒）：1 fps
        - 中等视频（30-120秒）：0.5 fps
        - 长视频（>120秒）：动态调整以不超过max_frames
        
        Args:
            duration: 视频时长（秒）
            max_frames: 最大帧数限制
            
        Returns:
            自适应帧率（fps）
        """
        if duration <= 0:
            return 1.0
        
        # 短视频：1 fps
        if duration < 30:
            return 1.0
        
        # 中等视频：0.5 fps
        if duration < 120:
            return 0.5
        
        # 长视频：动态调整以不超过max_frames
        # 计算需要的fps以达到max_frames
        target_fps = max_frames / duration
        
        # 确保fps不低于0.1（每10秒一帧）
        return max(0.1, min(target_fps, 1.0))
    
    def extract_frames(
        self,
        video_path: str,
        duration: float,
        max_frames: int = 1000,
        progress_callback=None,
    ) -> list:
        """
        从视频中提取关键帧

        此方法执行以下操作：
        1. 计算自适应帧率
        2. 按时间戳提取帧
        3. 确保帧按时间戳严格递增排序
        4. 返回Frame对象列表

        Args:
            video_path: 视频文件路径
            duration: 视频时长（秒）
            max_frames: 最大帧数限制
            progress_callback: 可选，callable(done, total)，每提取若干帧调用一次

        Returns:
            Frame对象列表，按时间戳递增排序

        Raises:
            VideoDecodingError: 帧提取失败时抛出
        """
        from src.models.preprocessing import Frame
        import numpy as np
        import cv2

        try:
            # 步骤 1: 计算自适应帧率
            fps = self.calculate_adaptive_fps(duration, max_frames)
            logger.info(f"使用自适应帧率: {fps} fps (视频时长: {duration}秒)")

            # 步骤 2: 打开视频文件
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                raise VideoDecodingError(f"无法打开视频文件: {video_path}")

            # 获取视频原始帧率
            video_fps = cap.get(cv2.CAP_PROP_FPS)
            if video_fps <= 0:
                video_fps = 30.0  # 默认帧率

            # 步骤 3: 计算需要提取的时间戳
            interval = 1.0 / fps  # 提取间隔（秒）
            timestamps = []
            current_time = 0.0

            while current_time < duration:
                timestamps.append(current_time)
                current_time += interval

                # 确保不超过最大帧数
                if len(timestamps) >= max_frames:
                    break

            logger.info(f"计划提取 {len(timestamps)} 帧")

            # 步骤 4: 按时间戳提取帧
            frames = []
            total = len(timestamps)
            _cb_interval = max(1, total // 20)  # 每 5% 回调一次

            for frame_index, timestamp in enumerate(timestamps):
                # 设置视频位置到指定时间戳
                cap.set(cv2.CAP_PROP_POS_MSEC, timestamp * 1000)

                # 读取帧
                ret, frame_data = cap.read()

                if not ret:
                    logger.warning(f"无法读取时间戳 {timestamp}秒 的帧，跳过")
                    continue

                # 将帧编码为JPEG格式的字节数组
                success, buffer = cv2.imencode('.jpg', frame_data)
                if not success:
                    logger.warning(f"无法编码时间戳 {timestamp}秒 的帧，跳过")
                    continue

                image_bytes = buffer.tobytes()

                # 创建Frame对象
                frame = Frame(
                    timestamp=timestamp,
                    image_data=image_bytes,
                    frame_index=frame_index
                )

                frames.append(frame)

                if progress_callback and frame_index % _cb_interval == 0:
                    try:
                        progress_callback(frame_index, total)
                    except Exception:
                        pass
            
            # 释放视频资源
            cap.release()
            
            # 步骤 5: 确保帧按时间戳严格递增排序
            # 由于我们按顺序提取，帧应该已经排序，但为了确保正确性，我们验证
            for i in range(1, len(frames)):
                if frames[i].timestamp <= frames[i-1].timestamp:
                    raise VideoDecodingError(
                        f"帧时间戳顺序错误: 帧{i-1}={frames[i-1].timestamp}, "
                        f"帧{i}={frames[i].timestamp}"
                    )
            
            logger.info(f"成功提取 {len(frames)} 帧")
            
            if len(frames) == 0:
                raise VideoDecodingError("未能提取任何帧")
            
            return frames
            
        except cv2.error as e:
            error_msg = f"OpenCV错误: {str(e)}"
            logger.error(error_msg)
            raise VideoDecodingError(error_msg)
        except Exception as e:
            if isinstance(e, VideoDecodingError):
                raise
            error_msg = f"提取帧时发生错误: {str(e)}"
            logger.error(error_msg)
            raise VideoDecodingError(error_msg)
        finally:
            # 确保释放资源
            if 'cap' in locals() and cap is not None:
                cap.release()
    
    def extract_audio(
        self,
        video_path: str,
        duration: float,
        segment_duration: float = 2.0
    ) -> Optional['AudioData']:
        """
        提取音频轨道并分段
        
        此方法执行以下操作：
        1. 检测视频是否包含音频轨道
        2. 使用FFmpeg提取音频数据
        3. 将音频分段（默认每2秒一段）
        4. 返回AudioData对象
        
        Args:
            video_path: 视频文件路径
            duration: 视频时长（秒）
            segment_duration: 音频分段时长（秒），默认2秒
            
        Returns:
            AudioData对象，如果没有音频则返回None
            
        Raises:
            VideoDecodingError: 音频提取失败时抛出
        """
        from src.models.preprocessing import AudioData, AudioSegment
        
        try:
            # 步骤 1: 检测音频轨道
            probe = ffmpeg.probe(video_path)
            audio_stream = None
            
            for stream in probe.get('streams', []):
                if stream['codec_type'] == 'audio':
                    audio_stream = stream
                    break
            
            if not audio_stream:
                logger.info(f"视频 {video_path} 不包含音频轨道")
                return None
            
            # 获取采样率
            sample_rate = int(audio_stream.get('sample_rate', 44100))
            logger.info(f"检测到音频轨道，采样率: {sample_rate} Hz")
            
            # 步骤 2: 提取完整音频数据
            # 使用FFmpeg将音频转换为16kHz单声道WAV（Whisper要求格式）
            TARGET_RATE = 16000
            try:
                out, _ = (
                    ffmpeg
                    .input(video_path)
                    .output('pipe:', format='wav', acodec='pcm_s16le', ar=TARGET_RATE, ac=1)
                    .run(capture_stdout=True, capture_stderr=True, quiet=True)
                )
            except ffmpeg.Error as e:
                error_msg = f"FFmpeg音频提取失败: {e.stderr.decode() if e.stderr else str(e)}"
                logger.error(error_msg)
                raise VideoDecodingError(error_msg)

            # 步骤 3: 将音频分段
            audio_segments = []

            # 计算每段的字节数（单声道16位）
            bytes_per_second = TARGET_RATE * 1 * 2  # mono, 16-bit
            sample_rate = TARGET_RATE
            segment_bytes = int(bytes_per_second * segment_duration)
            
            # 跳过WAV文件头（44字节）
            audio_data = out[44:]
            
            current_time = 0.0
            offset = 0
            
            while current_time < duration and offset < len(audio_data):
                # 计算当前段的结束时间
                end_time = min(current_time + segment_duration, duration)
                
                # 提取当前段的数据
                end_offset = min(offset + segment_bytes, len(audio_data))
                segment_data = audio_data[offset:end_offset]
                
                if len(segment_data) > 0:
                    segment = AudioSegment(
                        start_time=current_time,
                        end_time=end_time,
                        audio_data=segment_data
                    )
                    audio_segments.append(segment)
                
                # 移动到下一段
                current_time = end_time
                offset = end_offset
            
            logger.info(f"成功提取 {len(audio_segments)} 个音频片段")
            
            # 步骤 4: 创建AudioData对象
            audio_data_obj = AudioData(
                sample_rate=sample_rate,
                audio_segments=audio_segments
            )
            
            return audio_data_obj
            
        except VideoDecodingError:
            raise
        except Exception as e:
            error_msg = f"提取音频时发生错误: {str(e)}"
            logger.error(error_msg)
            raise VideoDecodingError(error_msg)
    
    def extract_subtitles(
        self,
        video_path: str,
        subtitle_path: Optional[str] = None
    ) -> List['Subtitle']:
        """
        解析字幕文件（支持SRT、VTT格式）
        
        此方法执行以下操作：
        1. 检测字幕文件或内嵌字幕
        2. 解析SRT或VTT格式
        3. 提取字幕文本和时间戳
        4. 返回Subtitle对象列表
        
        Args:
            video_path: 视频文件路径
            subtitle_path: 外部字幕文件路径（可选）
            
        Returns:
            Subtitle对象列表，如果没有字幕则返回空列表
            
        Raises:
            VideoDecodingError: 字幕解析失败时抛出
        """
        from src.models.preprocessing import Subtitle
        import re
        
        try:
            subtitles = []
            
            # 如果提供了外部字幕文件
            if subtitle_path and Path(subtitle_path).exists():
                logger.info(f"解析外部字幕文件: {subtitle_path}")
                
                # 根据文件扩展名判断格式
                ext = Path(subtitle_path).suffix.lower()
                
                if ext == '.srt':
                    subtitles = self._parse_srt(subtitle_path)
                elif ext == '.vtt':
                    subtitles = self._parse_vtt(subtitle_path)
                else:
                    logger.warning(f"不支持的字幕格式: {ext}")
                    return []
            else:
                # 尝试检测内嵌字幕
                try:
                    probe = ffmpeg.probe(video_path)
                    
                    # 查找字幕流
                    subtitle_stream = None
                    for stream in probe.get('streams', []):
                        if stream['codec_type'] == 'subtitle':
                            subtitle_stream = stream
                            break
                    
                    if not subtitle_stream:
                        logger.info(f"视频 {video_path} 不包含字幕")
                        return []
                    
                    # 提取内嵌字幕（需要临时文件）
                    import tempfile
                    with tempfile.NamedTemporaryFile(suffix='.srt', delete=False) as tmp:
                        tmp_path = tmp.name
                    
                    try:
                        # 使用FFmpeg提取字幕
                        (
                            ffmpeg
                            .input(video_path)
                            .output(tmp_path, format='srt')
                            .overwrite_output()
                            .run(capture_stdout=True, capture_stderr=True, quiet=True)
                        )
                        
                        subtitles = self._parse_srt(tmp_path)
                    finally:
                        # 清理临时文件
                        Path(tmp_path).unlink(missing_ok=True)
                        
                except ffmpeg.Error as e:
                    logger.warning(f"提取内嵌字幕失败: {e.stderr.decode() if e.stderr else str(e)}")
                    return []
            
            logger.info(f"成功解析 {len(subtitles)} 条字幕")
            return subtitles
            
        except Exception as e:
            error_msg = f"解析字幕时发生错误: {str(e)}"
            logger.error(error_msg)
            raise VideoDecodingError(error_msg)
    
    def _parse_srt(self, srt_path: str) -> List['Subtitle']:
        """
        解析SRT格式字幕文件
        
        SRT格式示例：
        1
        00:00:00,000 --> 00:00:02,500
        这是第一条字幕
        
        Args:
            srt_path: SRT文件路径
            
        Returns:
            Subtitle对象列表
        """
        from src.models.preprocessing import Subtitle
        import re
        
        subtitles = []
        
        try:
            with open(srt_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # SRT时间戳格式: HH:MM:SS,mmm --> HH:MM:SS,mmm
            time_pattern = r'(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})'
            
            # 分割字幕块（以空行分隔）
            blocks = re.split(r'\n\s*\n', content.strip())
            
            for block in blocks:
                lines = block.strip().split('\n')
                
                if len(lines) < 3:
                    continue
                
                # 第一行是序号，第二行是时间戳，后续是字幕文本
                time_match = re.search(time_pattern, lines[1])
                
                if not time_match:
                    continue
                
                # 解析起始时间
                start_h, start_m, start_s, start_ms = map(int, time_match.groups()[:4])
                start_time = start_h * 3600 + start_m * 60 + start_s + start_ms / 1000.0
                
                # 解析结束时间
                end_h, end_m, end_s, end_ms = map(int, time_match.groups()[4:])
                end_time = end_h * 3600 + end_m * 60 + end_s + end_ms / 1000.0
                
                # 提取字幕文本（可能有多行）
                text = '\n'.join(lines[2:]).strip()
                
                if text:
                    subtitle = Subtitle(
                        start_time=start_time,
                        end_time=end_time,
                        text=text
                    )
                    subtitles.append(subtitle)
            
            return subtitles
            
        except Exception as e:
            logger.error(f"解析SRT文件失败: {str(e)}")
            raise
    
    def _parse_vtt(self, vtt_path: str) -> List['Subtitle']:
        """
        解析VTT格式字幕文件
        
        VTT格式示例：
        WEBVTT
        
        00:00:00.000 --> 00:00:02.500
        这是第一条字幕
        
        Args:
            vtt_path: VTT文件路径
            
        Returns:
            Subtitle对象列表
        """
        from src.models.preprocessing import Subtitle
        import re
        
        subtitles = []
        
        try:
            with open(vtt_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 检查VTT文件头
            if not content.startswith('WEBVTT'):
                raise ValueError("无效的VTT文件格式")
            
            # VTT时间戳格式: HH:MM:SS.mmm --> HH:MM:SS.mmm 或 MM:SS.mmm --> MM:SS.mmm
            time_pattern = r'(?:(\d{2}):)?(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(?:(\d{2}):)?(\d{2}):(\d{2})\.(\d{3})'
            
            # 分割字幕块（以空行分隔）
            blocks = re.split(r'\n\s*\n', content.strip())
            
            for block in blocks:
                lines = block.strip().split('\n')
                
                if len(lines) < 2:
                    continue
                
                # 查找时间戳行
                time_line_idx = -1
                for i, line in enumerate(lines):
                    if '-->' in line:
                        time_line_idx = i
                        break
                
                if time_line_idx == -1:
                    continue
                
                time_match = re.search(time_pattern, lines[time_line_idx])
                
                if not time_match:
                    continue
                
                groups = time_match.groups()
                
                # 解析起始时间
                start_h = int(groups[0]) if groups[0] else 0
                start_m = int(groups[1])
                start_s = int(groups[2])
                start_ms = int(groups[3])
                start_time = start_h * 3600 + start_m * 60 + start_s + start_ms / 1000.0
                
                # 解析结束时间
                end_h = int(groups[4]) if groups[4] else 0
                end_m = int(groups[5])
                end_s = int(groups[6])
                end_ms = int(groups[7])
                end_time = end_h * 3600 + end_m * 60 + end_s + end_ms / 1000.0
                
                # 提取字幕文本（时间戳行之后的所有行）
                text_lines = lines[time_line_idx + 1:]
                text = '\n'.join(text_lines).strip()
                
                if text:
                    subtitle = Subtitle(
                        start_time=start_time,
                        end_time=end_time,
                        text=text
                    )
                    subtitles.append(subtitle)
            
            return subtitles
            
        except Exception as e:
            logger.error(f"解析VTT文件失败: {str(e)}")
            raise
    
    def process_video_complete(
        self,
        video_id: UUID,
        video_path: str,
        db: Session,
        subtitle_path: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        完整的视频处理工作流程，编排所有预处理步骤并管理状态
        
        此方法执行以下操作：
        1. 调用decode_video解码视频并提取元数据（状态更新为PROCESSING）
        2. 调用extract_frames提取视频帧
        3. 调用extract_audio提取音频数据
        4. 调用extract_subtitles提取字幕
        5. 处理成功时更新状态为READY
        6. 处理失败时更新状态为FAILED并记录错误信息
        7. 记录所有状态转换
        
        Args:
            video_id: 视频ID
            video_path: 视频文件路径
            db: 数据库会话
            subtitle_path: 外部字幕文件路径（可选）
            
        Returns:
            包含完整处理结果的字典，包括：
            - video_id: 视频ID
            - metadata: 视频元数据
            - frames: 提取的帧列表
            - audio: 音频数据（如果有）
            - subtitles: 字幕列表（如果有）
            - status: 最终状态
            
        Raises:
            VideoDecodingError: 处理失败时抛出
        """
        try:
            logger.info(f"开始完整视频处理流程: video_id={video_id}, path={video_path}")
            
            # 步骤 1: 解码视频并提取元数据（状态自动更新为PROCESSING）
            logger.info(f"[{video_id}] 状态转换: -> PROCESSING")
            metadata = self.decode_video(
                video_id=video_id,
                video_path=video_path,
                db=db
            )
            logger.info(f"[{video_id}] 视频解码完成，元数据: duration={metadata['duration']}s, "
                       f"resolution={metadata['width']}x{metadata['height']}, "
                       f"fps={metadata['fps']}, has_audio={metadata['has_audio']}")
            
            # 步骤 2: 提取视频帧
            logger.info(f"[{video_id}] 开始提取视频帧")
            frames = self.extract_frames(
                video_path=video_path,
                duration=metadata['duration']
            )
            logger.info(f"[{video_id}] 成功提取 {len(frames)} 帧")
            
            # 步骤 3: 提取音频（如果有）
            audio_data = None
            if metadata['has_audio']:
                logger.info(f"[{video_id}] 开始提取音频")
                audio_data = self.extract_audio(
                    video_path=video_path,
                    duration=metadata['duration']
                )
                if audio_data:
                    logger.info(f"[{video_id}] 成功提取音频，"
                               f"采样率={audio_data.sample_rate}Hz, "
                               f"片段数={len(audio_data.audio_segments)}")
                else:
                    logger.warning(f"[{video_id}] 音频提取返回None")
            else:
                logger.info(f"[{video_id}] 视频不包含音频轨道，跳过音频提取")
            
            # 步骤 4: 提取字幕（如果有）
            logger.info(f"[{video_id}] 开始提取字幕")
            subtitles = self.extract_subtitles(
                video_path=video_path,
                subtitle_path=subtitle_path
            )
            
            if subtitles:
                logger.info(f"[{video_id}] 成功提取 {len(subtitles)} 条字幕")
                # 更新元数据中的字幕标志
                VideoCRUD.update(
                    db=db,
                    video_id=video_id,
                    video_metadata={
                        **metadata,
                        'hasSubtitles': True
                    }
                )
            else:
                logger.info(f"[{video_id}] 视频不包含字幕")
            
            # 步骤 5: 所有步骤成功完成，更新状态为READY
            logger.info(f"[{video_id}] 状态转换: PROCESSING -> READY")
            VideoCRUD.update_status(
                db=db,
                video_id=video_id,
                status=VideoStatus.READY
            )
            logger.info(f"[{video_id}] 视频处理完成，状态已更新为READY")
            
            # 步骤 6: 返回完整的处理结果
            result = {
                'video_id': str(video_id),
                'metadata': metadata,
                'frames': frames,
                'audio': audio_data,
                'subtitles': subtitles,
                'status': VideoStatus.READY.value
            }
            
            logger.info(f"[{video_id}] 完整视频处理流程成功完成")
            return result
            
        except VideoDecodingError as e:
            # 视频处理失败，更新状态为FAILED
            error_message = f"视频处理失败: {str(e)}"
            logger.error(f"[{video_id}] {error_message}")
            logger.info(f"[{video_id}] 状态转换: PROCESSING -> FAILED")
            
            VideoCRUD.update_status(
                db=db,
                video_id=video_id,
                status=VideoStatus.FAILED,
                error_message=error_message
            )
            
            logger.error(f"[{video_id}] 视频处理失败，状态已更新为FAILED，错误: {error_message}")
            raise
            
        except Exception as e:
            # 处理其他未预期的错误
            error_message = f"处理视频时发生未知错误: {str(e)}"
            logger.error(f"[{video_id}] {error_message}", exc_info=True)
            logger.info(f"[{video_id}] 状态转换: PROCESSING -> FAILED")
            
            VideoCRUD.update_status(
                db=db,
                video_id=video_id,
                status=VideoStatus.FAILED,
                error_message=error_message
            )
            
            logger.error(f"[{video_id}] 视频处理失败，状态已更新为FAILED，错误: {error_message}")
            raise VideoDecodingError(error_message)
    
    def process_video(self, video_path: str) -> dict:
        """
        处理视频文件（已弃用，请使用process_video_complete）
        
        Args:
            video_path: 视频文件路径
            
        Returns:
            包含视频数据的字典
        """
        # TODO: 实现完整的视频处理逻辑（帧提取、音频、字幕等）
        raise NotImplementedError("Complete video processing not yet implemented")


    def extract_audio(
        self,
        video_path: str,
        duration: float,
        segment_duration: float = 2.0
    ) -> Optional['AudioData']:
        """
        提取音频轨道并分段

        此方法执行以下操作：
        1. 检测视频是否包含音频轨道
        2. 使用FFmpeg提取音频数据
        3. 将音频分段（默认每2秒一段）
        4. 返回AudioData对象

        Args:
            video_path: 视频文件路径
            duration: 视频时长（秒）
            segment_duration: 音频分段时长（秒），默认2秒

        Returns:
            AudioData对象，如果没有音频则返回None

        Raises:
            VideoDecodingError: 音频提取失败时抛出
        """
        from src.models.preprocessing import AudioData, AudioSegment
        import io

        try:
            # 步骤 1: 检测音频轨道
            probe = ffmpeg.probe(video_path)
            audio_stream = None

            for stream in probe.get('streams', []):
                if stream['codec_type'] == 'audio':
                    audio_stream = stream
                    break

            if not audio_stream:
                logger.info(f"视频 {video_path} 不包含音频轨道")
                return None

            # 获取采样率
            sample_rate = int(audio_stream.get('sample_rate', 44100))
            logger.info(f"检测到音频轨道，采样率: {sample_rate} Hz")

            # 步骤 2: 提取完整音频数据（重采样为16kHz单声道，Whisper要求格式）
            TARGET_RATE = 16000
            try:
                out, _ = (
                    ffmpeg
                    .input(video_path)
                    .output('pipe:', format='wav', acodec='pcm_s16le', ar=TARGET_RATE, ac=1)
                    .run(capture_stdout=True, capture_stderr=True, quiet=True)
                )
            except ffmpeg.Error as e:
                error_msg = f"FFmpeg音频提取失败: {e.stderr.decode() if e.stderr else str(e)}"
                logger.error(error_msg)
                raise VideoDecodingError(error_msg)

            # 步骤 3: 将音频分段
            audio_segments = []
            sample_rate = TARGET_RATE

            # 计算每段的字节数（单声道16位）
            bytes_per_second = TARGET_RATE * 1 * 2  # mono, 16-bit
            segment_bytes = int(bytes_per_second * segment_duration)

            # 跳过WAV文件头（44字节）
            audio_data = out[44:]

            current_time = 0.0
            offset = 0

            while current_time < duration and offset < len(audio_data):
                # 计算当前段的结束时间
                end_time = min(current_time + segment_duration, duration)

                # 提取当前段的数据
                end_offset = min(offset + segment_bytes, len(audio_data))
                segment_data = audio_data[offset:end_offset]

                if len(segment_data) > 0:
                    segment = AudioSegment(
                        start_time=current_time,
                        end_time=end_time,
                        audio_data=segment_data
                    )
                    audio_segments.append(segment)

                # 移动到下一段
                current_time = end_time
                offset = end_offset

            logger.info(f"成功提取 {len(audio_segments)} 个音频片段")

            # 步骤 4: 创建AudioData对象
            audio_data_obj = AudioData(
                sample_rate=sample_rate,
                audio_segments=audio_segments
            )

            return audio_data_obj

        except VideoDecodingError:
            raise
        except Exception as e:
            error_msg = f"提取音频时发生错误: {str(e)}"
            logger.error(error_msg)
            raise VideoDecodingError(error_msg)

    def extract_subtitles(
        self,
        video_path: str,
        subtitle_path: Optional[str] = None
    ) -> List['Subtitle']:
        """
        解析字幕文件（支持SRT、VTT格式）

        此方法执行以下操作：
        1. 检测字幕文件或内嵌字幕
        2. 解析SRT或VTT格式
        3. 提取字幕文本和时间戳
        4. 返回Subtitle对象列表

        Args:
            video_path: 视频文件路径
            subtitle_path: 外部字幕文件路径（可选）

        Returns:
            Subtitle对象列表，如果没有字幕则返回空列表

        Raises:
            VideoDecodingError: 字幕解析失败时抛出
        """
        from src.models.preprocessing import Subtitle
        import re

        try:
            subtitles = []

            # 如果提供了外部字幕文件
            if subtitle_path and Path(subtitle_path).exists():
                logger.info(f"解析外部字幕文件: {subtitle_path}")

                # 根据文件扩展名判断格式
                ext = Path(subtitle_path).suffix.lower()

                if ext == '.srt':
                    subtitles = self._parse_srt(subtitle_path)
                elif ext == '.vtt':
                    subtitles = self._parse_vtt(subtitle_path)
                else:
                    logger.warning(f"不支持的字幕格式: {ext}")
                    return []
            else:
                # 尝试检测内嵌字幕
                try:
                    probe = ffmpeg.probe(video_path)

                    # 查找字幕流
                    subtitle_stream = None
                    for stream in probe.get('streams', []):
                        if stream['codec_type'] == 'subtitle':
                            subtitle_stream = stream
                            break

                    if not subtitle_stream:
                        logger.info(f"视频 {video_path} 不包含字幕")
                        return []

                    # 提取内嵌字幕（需要临时文件）
                    import tempfile
                    with tempfile.NamedTemporaryFile(suffix='.srt', delete=False) as tmp:
                        tmp_path = tmp.name

                    try:
                        # 使用FFmpeg提取字幕
                        (
                            ffmpeg
                            .input(video_path)
                            .output(tmp_path, format='srt')
                            .overwrite_output()
                            .run(capture_stdout=True, capture_stderr=True, quiet=True)
                        )

                        subtitles = self._parse_srt(tmp_path)
                    finally:
                        # 清理临时文件
                        Path(tmp_path).unlink(missing_ok=True)

                except ffmpeg.Error as e:
                    logger.warning(f"提取内嵌字幕失败: {e.stderr.decode() if e.stderr else str(e)}")
                    return []

            logger.info(f"成功解析 {len(subtitles)} 条字幕")
            return subtitles

        except Exception as e:
            error_msg = f"解析字幕时发生错误: {str(e)}"
            logger.error(error_msg)
            raise VideoDecodingError(error_msg)

    def _parse_srt(self, srt_path: str) -> List['Subtitle']:
        """
        解析SRT格式字幕文件

        SRT格式示例：
        1
        00:00:00,000 --> 00:00:02,500
        这是第一条字幕

        Args:
            srt_path: SRT文件路径

        Returns:
            Subtitle对象列表
        """
        from src.models.preprocessing import Subtitle
        import re

        subtitles = []

        try:
            with open(srt_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # SRT时间戳格式: HH:MM:SS,mmm --> HH:MM:SS,mmm
            time_pattern = r'(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})'

            # 分割字幕块（以空行分隔）
            blocks = re.split(r'\n\s*\n', content.strip())

            for block in blocks:
                lines = block.strip().split('\n')

                if len(lines) < 3:
                    continue

                # 第一行是序号，第二行是时间戳，后续是字幕文本
                time_match = re.search(time_pattern, lines[1])

                if not time_match:
                    continue

                # 解析起始时间
                start_h, start_m, start_s, start_ms = map(int, time_match.groups()[:4])
                start_time = start_h * 3600 + start_m * 60 + start_s + start_ms / 1000.0

                # 解析结束时间
                end_h, end_m, end_s, end_ms = map(int, time_match.groups()[4:])
                end_time = end_h * 3600 + end_m * 60 + end_s + end_ms / 1000.0

                # 提取字幕文本（可能有多行）
                text = '\n'.join(lines[2:]).strip()

                if text:
                    subtitle = Subtitle(
                        start_time=start_time,
                        end_time=end_time,
                        text=text
                    )
                    subtitles.append(subtitle)

            return subtitles

        except Exception as e:
            logger.error(f"解析SRT文件失败: {str(e)}")
            raise

    def _parse_vtt(self, vtt_path: str) -> List['Subtitle']:
        """
        解析VTT格式字幕文件

        VTT格式示例：
        WEBVTT

        00:00:00.000 --> 00:00:02.500
        这是第一条字幕

        Args:
            vtt_path: VTT文件路径

        Returns:
            Subtitle对象列表
        """
        from src.models.preprocessing import Subtitle
        import re

        subtitles = []

        try:
            with open(vtt_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # 检查VTT文件头
            if not content.startswith('WEBVTT'):
                raise ValueError("无效的VTT文件格式")

            # VTT时间戳格式: HH:MM:SS.mmm --> HH:MM:SS.mmm 或 MM:SS.mmm --> MM:SS.mmm
            time_pattern = r'(?:(\d{2}):)?(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(?:(\d{2}):)?(\d{2}):(\d{2})\.(\d{3})'

            # 分割字幕块（以空行分隔）
            blocks = re.split(r'\n\s*\n', content.strip())

            for block in blocks:
                lines = block.strip().split('\n')

                if len(lines) < 2:
                    continue

                # 查找时间戳行
                time_line_idx = -1
                for i, line in enumerate(lines):
                    if '-->' in line:
                        time_line_idx = i
                        break

                if time_line_idx == -1:
                    continue

                time_match = re.search(time_pattern, lines[time_line_idx])

                if not time_match:
                    continue

                groups = time_match.groups()

                # 解析起始时间
                start_h = int(groups[0]) if groups[0] else 0
                start_m = int(groups[1])
                start_s = int(groups[2])
                start_ms = int(groups[3])
                start_time = start_h * 3600 + start_m * 60 + start_s + start_ms / 1000.0

                # 解析结束时间
                end_h = int(groups[4]) if groups[4] else 0
                end_m = int(groups[5])
                end_s = int(groups[6])
                end_ms = int(groups[7])
                end_time = end_h * 3600 + end_m * 60 + end_s + end_ms / 1000.0

                # 提取字幕文本（时间戳行之后的所有行）
                text_lines = lines[time_line_idx + 1:]
                text = '\n'.join(text_lines).strip()

                if text:
                    subtitle = Subtitle(
                        start_time=start_time,
                        end_time=end_time,
                        text=text
                    )
                    subtitles.append(subtitle)

            return subtitles

        except Exception as e:
            logger.error(f"解析VTT文件失败: {str(e)}")
            raise


    def process_video_complete(
        self,
        video_id: UUID,
        video_path: str,
        db: Session,
        subtitle_path: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        完整的视频处理工作流程，编排所有预处理步骤并管理状态

        此方法执行以下操作：
        1. 调用decode_video解码视频并提取元数据（状态更新为PROCESSING）
        2. 调用extract_frames提取视频帧
        3. 调用extract_audio提取音频数据
        4. 调用extract_subtitles提取字幕
        5. 处理成功时更新状态为READY
        6. 处理失败时更新状态为FAILED并记录错误信息
        7. 记录所有状态转换

        Args:
            video_id: 视频ID
            video_path: 视频文件路径
            db: 数据库会话
            subtitle_path: 外部字幕文件路径（可选）

        Returns:
            包含完整处理结果的字典，包括：
            - video_id: 视频ID
            - metadata: 视频元数据
            - frames: 提取的帧列表
            - audio: 音频数据（如果有）
            - subtitles: 字幕列表（如果有）
            - status: 最终状态

        Raises:
            VideoDecodingError: 处理失败时抛出
        """
        try:
            logger.info(f"开始完整视频处理流程: video_id={video_id}, path={video_path}")

            # 步骤 1: 解码视频并提取元数据（状态自动更新为PROCESSING）
            logger.info(f"[{video_id}] 状态转换: -> PROCESSING")
            metadata = self.decode_video(
                video_id=video_id,
                video_path=video_path,
                db=db
            )
            logger.info(f"[{video_id}] 视频解码完成，元数据: duration={metadata['duration']}s, "
                       f"resolution={metadata['width']}x{metadata['height']}, "
                       f"fps={metadata['fps']}, has_audio={metadata['has_audio']}")

            # 步骤 2: 提取视频帧
            logger.info(f"[{video_id}] 开始提取视频帧")
            frames = self.extract_frames(
                video_path=video_path,
                duration=metadata['duration']
            )
            logger.info(f"[{video_id}] 成功提取 {len(frames)} 帧")

            # 步骤 3: 提取音频（如果有）
            audio_data = None
            if metadata['has_audio']:
                logger.info(f"[{video_id}] 开始提取音频")
                audio_data = self.extract_audio(
                    video_path=video_path,
                    duration=metadata['duration']
                )
                if audio_data:
                    logger.info(f"[{video_id}] 成功提取音频，"
                               f"采样率={audio_data.sample_rate}Hz, "
                               f"片段数={len(audio_data.audio_segments)}")
                else:
                    logger.warning(f"[{video_id}] 音频提取返回None")
            else:
                logger.info(f"[{video_id}] 视频不包含音频轨道，跳过音频提取")

            # 步骤 4: 提取字幕（如果有）
            logger.info(f"[{video_id}] 开始提取字幕")
            subtitles = self.extract_subtitles(
                video_path=video_path,
                subtitle_path=subtitle_path
            )

            if subtitles:
                logger.info(f"[{video_id}] 成功提取 {len(subtitles)} 条字幕")
                # 更新元数据中的字幕标志
                VideoCRUD.update(
                    db=db,
                    video_id=video_id,
                    video_metadata={
                        **metadata,
                        'hasSubtitles': True
                    }
                )
            else:
                logger.info(f"[{video_id}] 视频不包含字幕")

            # 步骤 5: 所有步骤成功完成，更新状态为READY
            logger.info(f"[{video_id}] 状态转换: PROCESSING -> READY")
            VideoCRUD.update_status(
                db=db,
                video_id=video_id,
                status=VideoStatus.READY
            )
            logger.info(f"[{video_id}] 视频处理完成，状态已更新为READY")

            # 步骤 6: 返回完整的处理结果
            result = {
                'video_id': str(video_id),
                'metadata': metadata,
                'frames': frames,
                'audio': audio_data,
                'subtitles': subtitles,
                'status': VideoStatus.READY.value
            }

            logger.info(f"[{video_id}] 完整视频处理流程成功完成")
            return result

        except VideoDecodingError as e:
            # 视频处理失败，更新状态为FAILED
            error_message = f"视频处理失败: {str(e)}"
            logger.error(f"[{video_id}] {error_message}")
            logger.info(f"[{video_id}] 状态转换: PROCESSING -> FAILED")

            VideoCRUD.update_status(
                db=db,
                video_id=video_id,
                status=VideoStatus.FAILED,
                error_message=error_message
            )

            logger.error(f"[{video_id}] 视频处理失败，状态已更新为FAILED，错误: {error_message}")
            raise

        except Exception as e:
            # 处理其他未预期的错误
            error_message = f"处理视频时发生未知错误: {str(e)}"
            logger.error(f"[{video_id}] {error_message}", exc_info=True)
            logger.info(f"[{video_id}] 状态转换: PROCESSING -> FAILED")

            VideoCRUD.update_status(
                db=db,
                video_id=video_id,
                status=VideoStatus.FAILED,
                error_message=error_message
            )

            logger.error(f"[{video_id}] 视频处理失败，状态已更新为FAILED，错误: {error_message}")
            raise VideoDecodingError(error_message)


