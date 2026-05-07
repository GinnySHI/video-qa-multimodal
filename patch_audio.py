f = '/app/src/tasks/video_tasks.py'
c = open(f, encoding='utf-8-sig').read()
old = '        # 提取音频特征（如果有）\n        audio_features = []\n        if video.video_metadata and video.video_metadata.get("hasAudio"):\n            audio_data = preprocessor.extract_audio(video_path, video.duration)\n            if audio_data:\n                audio_features, _ = extractor.extract_audio_features(audio_data, UUID(video_id))\n                logger.info(f"Extracted {len(audio_features)} audio features")'
new = '        # 提取音频特征（如果有）\n        audio_features = []\n        try:\n            audio_data = preprocessor.extract_audio(video_path, video.duration)\n            if audio_data and len(audio_data) > 0:\n                audio_features, _ = extractor.extract_audio_features(audio_data, UUID(video_id))\n                logger.info(f"Extracted {len(audio_features)} audio features")\n            else:\n                logger.info("No audio data, skipping audio features")\n        except Exception as ae:\n            logger.warning(f"Audio extraction skipped: {ae}")'
if old in c:
    c = c.replace(old, new)
    open(f, 'w', encoding='utf-8').write(c)
    print('Patched OK')
else:
    print('Pattern not found, showing audio lines:')
    for i, line in enumerate(c.split('\n')):
        if 'hasAudio' in line or 'audio_data' in line or 'audio_features' in line:
            print(i, repr(line))
