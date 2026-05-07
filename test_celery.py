import traceback
try:
    from src.tasks.video_tasks import process_video_task
    print("Import OK")
    result = process_video_task.delay('test-video-id')
    print('Task ID:', result.id)
except Exception as e:
    print('ERROR:', e)
    traceback.print_exc()
