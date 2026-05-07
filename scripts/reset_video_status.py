"""
Reset a video's status back to READY.
Usage: python scripts/reset_video_status.py <video_id_or_filename>
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database.connection import SessionLocal
from src.database.crud import VideoCRUD
from src.database.models import VideoStatus

def reset(query: str):
    db = SessionLocal()
    try:
        # Try by filename first
        videos = db.execute(
            __import__("sqlalchemy").text(
                "SELECT id, filename, status FROM videos WHERE filename ILIKE :q OR CAST(id AS TEXT) = :q"
            ),
            {"q": f"%{query}%"},
        ).fetchall()

        if not videos:
            print(f"No video found matching '{query}'")
            return

        for row in videos:
            vid_id, filename, status = row
            print(f"  {vid_id}  {filename}  (current: {status})")
            from uuid import UUID
            VideoCRUD.update_status(db=db, video_id=UUID(str(vid_id)), status=VideoStatus.READY, error_message=None)
            print(f"  -> reset to READY")
        db.commit()
    finally:
        db.close()

if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else "bupt2025"
    reset(q)
