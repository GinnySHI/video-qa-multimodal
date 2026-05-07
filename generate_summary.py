"""
One-shot script: generate summary + suggested_questions for a READY video
that was processed before the _generate_video_intelligence fix.
Usage: python generate_summary.py <video_id>
"""
import os, sys
os.environ.setdefault("DB_HOST", "localhost")
os.environ.setdefault("DB_PORT", "5432")
os.environ.setdefault("DB_NAME", "video_qa_db")
os.environ.setdefault("DB_USER", "postgres")
os.environ.setdefault("DB_PASSWORD", "postgres")
os.environ.setdefault("REDIS_HOST", "localhost")
os.environ.setdefault("SECRET_KEY", "dev-secret-key")

video_id = sys.argv[1] if len(sys.argv) > 1 else "8dc9c562-93fd-4575-aa74-b328b0917b3e"

from src.database.connection import SessionLocal
from src.database.crud import VideoCRUD
from src.video_preprocessor.preprocessor import VideoPreprocessor
from uuid import UUID

db = SessionLocal()
video = VideoCRUD.get_by_id(db, UUID(video_id))
if not video:
    print(f"Video {video_id} not found")
    sys.exit(1)

print(f"Video: {video.filename}, status: {video.status}")

video_path = f"./data/videos/{video.id}.mp4"
preprocessor = VideoPreprocessor()
print("Extracting frames...")
frames = preprocessor.extract_frames(video_path, video.duration)
print(f"Got {len(frames)} frames")

from src.tasks.video_tasks import _generate_video_intelligence
print("Generating intelligence...")
_generate_video_intelligence(
    video_id=video_id,
    video_path=video_path,
    frames=frames,
    db=db,
)
db.commit()
db.close()
print("Done.")
