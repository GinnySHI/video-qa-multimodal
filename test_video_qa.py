"""
视频问答端到端测试脚本
用法: python test_video_qa.py
"""
import requests
import time
import sys
import os

BASE_URL = "http://127.0.0.1:8000"
# VIDEO_PATH = r"E:\grade4second\Design and Implementation of a Video Question-Answering System Based on a Multimodal Large Model\data\iphone_bed.mp4"
VIDEO_PATH = r"C:\Users\24074\Videos\bupt2025_clip.mp4"
QUESTIONS = [
    "请描述视频中出现的主要物体和场景",
    "视频中的人物在做什么事情？请详细描述",
    "这个视频拍摄的是什么地方，有哪些内容？",
]

# 全局 session，禁用系统代理（绕过 Clash/V2Ray 等代理软件）
session = requests.Session()
session.trust_env = False


def check_service():
    try:
        r = session.get(f"{BASE_URL}/health", timeout=5)
        print(f"✓ 服务状态: {r.status_code} {r.text[:100]}")
        return r.status_code == 200
    except Exception as e:
        print(f"✗ 服务连接失败: {e}")
        return False


def upload_video(video_path: str) -> str | None:
    print(f"\n[1] 上传视频: {os.path.basename(video_path)}")
    if not os.path.exists(video_path):
        print(f"✗ 文件不存在: {video_path}")
        return None

    file_size_mb = os.path.getsize(video_path) / (1024 * 1024)
    print(f"   文件大小: {file_size_mb:.1f} MB")

    with open(video_path, "rb") as f:
        r = session.post(
            f"{BASE_URL}/api/videos/upload",
            files={"file": (os.path.basename(video_path), f, "video/mp4")},
            timeout=120
        )

    if r.status_code == 201:
        data = r.json()
        video_id = data["video_id"]
        print(f"✓ 上传成功, video_id: {video_id}")
        return video_id
    else:
        print(f"✗ 上传失败: {r.status_code} {r.text}")
        return None


def wait_for_ready(video_id: str, timeout: int = 600) -> bool:
    print(f"\n[2] 等待视频处理完成（含特征提取，最长{timeout}s）...")
    start = time.time()
    while time.time() - start < timeout:
        r = session.get(f"{BASE_URL}/api/videos/{video_id}", timeout=10)
        if r.status_code == 200:
            data = r.json()
            status = data["status"]
            elapsed = time.time() - start
            print(f"   状态: {status} ({elapsed:.0f}s)", end="\r")
            if status == "READY":
                print(f"\n✓ 处理完成 (耗时 {elapsed:.1f}s)")
                if data.get("duration"):
                    print(f"   时长: {data['duration']:.1f}s  分辨率: {data.get('width')}x{data.get('height')}")
                return True
            elif status == "FAILED":
                print(f"\n✗ 处理失败: {data.get('error_message')}")
                return False
        time.sleep(2)
    print(f"\n✗ 超时 ({timeout}s)")
    return False


def ask_question(video_id: str, question: str) -> None:
    print(f"\n   问: {question}")
    t0 = time.time()
    r = session.post(
        f"{BASE_URL}/api/qa/ask",
        json={"video_id": video_id, "question": question},
        timeout=60
    )
    elapsed = time.time() - t0

    if r.status_code == 200:
        data = r.json()
        print(f"   答: {data.get('answer', '(无回答)')}")
        print(f"   置信度: {data.get('confidence', 'N/A')}  耗时: {elapsed:.2f}s  缓存: {data.get('cached', False)}")
    else:
        print(f"   ✗ 请求失败: {r.status_code} {r.text}")


def main():
    print("=" * 60)
    print("视频问答系统测试")
    print("=" * 60)

    if not check_service():
        print("\n服务未响应，请检查容器状态:")
        print("  docker-compose -f docker-compose.dev.yml ps")
        sys.exit(1)

    video_id = upload_video(VIDEO_PATH)
    if not video_id:
        sys.exit(1)

    if not wait_for_ready(video_id):
        sys.exit(1)

    print(f"\n[3] 开始问答测试 (video_id: {video_id})")
    print("-" * 40)
    for q in QUESTIONS:
        ask_question(video_id, q)

    print(f"\n[4] 缓存命中测试 (重复第一个问题)")
    ask_question(video_id, QUESTIONS[0])

    print("\n" + "=" * 60)
    print("测试完成")


if __name__ == "__main__":
    main()
