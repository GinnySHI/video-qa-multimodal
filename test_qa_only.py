"""
仅测试问答（跳过上传），用于已处理完的视频
用法: python test_qa_only.py <video_id>
"""
import requests
import sys
import time

BASE_URL = "http://127.0.0.1:8000"

QUESTIONS = [
    "请描述视频中出现的主要物体和场景",
    "视频中的人物在做什么事情？请详细描述",
    "这个视频拍摄的是什么地方，有哪些内容？",
]

session = requests.Session()
session.trust_env = False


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
        print(f"   ✗ 请求失败: {r.status_code} {r.text[:200]}")


def main():
    video_id = sys.argv[1] if len(sys.argv) > 1 else "5df795fe-499f-40e9-a498-ac9ab20a8e4c"
    print(f"测试 video_id: {video_id}")
    print("-" * 50)

    for q in QUESTIONS:
        ask_question(video_id, q)

    print(f"\n[缓存命中测试]")
    ask_question(video_id, QUESTIONS[0])


if __name__ == "__main__":
    main()
