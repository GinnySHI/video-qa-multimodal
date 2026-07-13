"""Resumable low-concurrency downloader for public Hugging Face dataset files.

This fallback deliberately uses ordinary resolved HTTP URLs instead of the Xet
client.  It is useful on networks where many concurrent Xet token refreshes
trigger HTTP 429.  Existing files are verified by byte size and skipped.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote

import requests
from huggingface_hub import HfApi

_LOCAL = threading.local()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo")
    parser.add_argument("output", type=Path)
    parser.add_argument("--pattern", default="*")
    parser.add_argument("--revision", default="main")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--retries", type=int, default=30)
    return parser.parse_args()


def session() -> requests.Session:
    value = getattr(_LOCAL, "session", None)
    if value is None:
        value = requests.Session()
        value.headers["User-Agent"] = "videoqa-research-dataset-downloader/1.0"
        _LOCAL.session = value
    return value


def download_one(
    repo: str,
    revision: str,
    output: Path,
    filename: str,
    expected_size: int,
    retries: int,
) -> str:
    target = output / filename
    if target.is_file() and target.stat().st_size == expected_size:
        return "skipped"
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".part")
    url = (
        f"https://huggingface.co/datasets/{repo}/resolve/"
        f"{quote(revision, safe='')}/{quote(filename, safe='/')}"
    )
    for attempt in range(retries):
        try:
            with session().get(
                url, stream=True, timeout=(30, 180), allow_redirects=True
            ) as response:
                if response.status_code in {429, 500, 502, 503, 504}:
                    raise requests.HTTPError(
                        f"retryable HTTP {response.status_code}", response=response
                    )
                response.raise_for_status()
                with temporary.open("wb") as handle:
                    for chunk in response.iter_content(chunk_size=2**20):
                        if chunk:
                            handle.write(chunk)
            if temporary.stat().st_size != expected_size:
                raise IOError(
                    f"size mismatch for {filename}: {temporary.stat().st_size} != {expected_size}"
                )
            os.replace(temporary, target)
            return "downloaded"
        except (OSError, requests.RequestException):
            if attempt + 1 == retries:
                raise
            time.sleep(min(60.0, 2.0 ** min(attempt, 5)) + random.random())
    raise AssertionError("unreachable")


def main() -> None:
    args = parse_args()
    info = HfApi().dataset_info(args.repo, revision=args.revision, files_metadata=True)
    files = [
        (item.rfilename, int(item.size or 0))
        for item in info.siblings
        if fnmatch.fnmatch(item.rfilename, args.pattern)
    ]
    if not files:
        raise ValueError(f"no files match {args.pattern!r}")
    completed = 0
    downloaded = 0
    skipped = 0
    bytes_total = sum(size for _, size in files)
    print(
        f"repo={args.repo} files={len(files)} size_gb={bytes_total / 2**30:.2f} "
        f"workers={args.workers}",
        flush=True,
    )
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(
                download_one,
                args.repo,
                args.revision,
                args.output,
                filename,
                size,
                args.retries,
            ): filename
            for filename, size in files
        }
        for future in as_completed(futures):
            status = future.result()
            completed += 1
            downloaded += status == "downloaded"
            skipped += status == "skipped"
            if completed == 1 or completed % 100 == 0 or completed == len(files):
                print(
                    f"files={completed}/{len(files)} downloaded={downloaded} skipped={skipped}",
                    flush=True,
                )


if __name__ == "__main__":
    main()
