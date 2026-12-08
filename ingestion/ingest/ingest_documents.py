#!/usr/bin/env python3
import argparse
import os
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAG_BOT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(RAG_BOT_ROOT))
from database.connect import get_connection  # noqa: E402
from database.query import run_query  # noqa: E402

PDF_DIR = Path(os.environ.get("PDF_DIR", "~/Documents/data/rag-docs")).expanduser()
UPLOAD_SCRIPT = RAG_BOT_ROOT / "upload.py"


def count_pending(conn):
    rows = run_query(conn, "count_pending_documents")
    return rows[0][0]


def pick_and_lock(conn):
    rows = run_query(conn, "pick_pending_document")
    conn.commit()
    return rows[0] if rows else None


def download_pdf(record_id, pdf_url):
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    dest = PDF_DIR / f"{record_id}.pdf"
    if dest.exists():
        if is_pdf(dest.read_bytes()[:5]):
            return dest
        dest.unlink()  # left over from an earlier bad download
    req = urllib.request.Request(pdf_url, headers={"User-Agent": "curl/7.88.1"})
    with urllib.request.urlopen(req) as r:
        data = r.read()
    if not is_pdf(data):
        raise RuntimeError(
            f"server returned {r.headers.get('Content-Type', 'unknown content')}, not a PDF "
            f"(starts with {data[:20]!r}); CDS may be serving its bot-check page"
        )
    dest.write_bytes(data)
    return dest


def is_pdf(data):
    return data.startswith(b"%PDF")


def set_download_status(conn, record_id, status):
    run_query(conn, "set_download_status", (status, record_id))
    conn.commit()


def set_extract_status(conn, record_id, status):
    run_query(conn, "set_extract_status", (status, record_id))
    conn.commit()


def run_upload_pipeline(pdf_path):
    import subprocess

    result = subprocess.run(
        [sys.executable, str(UPLOAD_SCRIPT), str(pdf_path)],
        cwd=str(RAG_BOT_ROOT),
    )
    if result.returncode != 0:
        raise RuntimeError(f"upload.py exited with code {result.returncode}")


def fmt_duration(seconds):
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h{m:02d}m{s:02d}s"
    if m:
        return f"{m}m{s:02d}s"
    return f"{s}s"


def process_worker(worker_id, args, total, progress):
    conn = get_connection()
    conn.autocommit = False
    try:
        while True:
            if progress["limit_sema"] is not None:
                if not progress["limit_sema"].acquire(blocking=False):
                    return

            row = pick_and_lock(conn)
            if row is None:
                if progress["limit_sema"] is not None:
                    progress["limit_sema"].release()
                return

            record_id, title, pdf_url = row
            t0 = time.monotonic()

            with progress["lock"]:
                idx = progress["started"] + 1
                progress["started"] += 1
                durations_snapshot = list(progress["durations"])

            eta_str = ""
            if durations_snapshot:
                avg = sum(durations_snapshot) / len(durations_snapshot)
                remaining = max(0, total - idx)
                effective_workers = min(args.workers, remaining + 1)
                eta_str = f"  ETA {fmt_duration(remaining * avg / effective_workers)}"

            worker_tag = f"[W{worker_id}] " if args.workers > 1 else ""
            print(
                f"\n[{idx}/{total}]{eta_str}  {worker_tag}"
                f"record {record_id}: {title or '(no title)'}"
            )

            try:
                pdf_path = download_pdf(record_id, pdf_url)
                print(f"  {worker_tag}Downloaded → {pdf_path}")
                set_download_status(conn, record_id, "downloaded")
            except Exception as e:
                print(f"  {worker_tag}Download failed: {e}", file=sys.stderr)
                set_download_status(conn, record_id, "failed")
                with progress["lock"]:
                    progress["done"] += 1
                    progress["durations"].append(time.monotonic() - t0)
                continue

            try:
                run_upload_pipeline(pdf_path)
                print(f"  {worker_tag}Upload pipeline complete.")
            except Exception as e:
                print(f"  {worker_tag}Upload pipeline failed: {e}", file=sys.stderr)
                set_extract_status(conn, record_id, "failed")
                with progress["lock"]:
                    progress["done"] += 1
                    progress["durations"].append(time.monotonic() - t0)
                continue

            set_extract_status(conn, record_id, "extracted")
            elapsed = time.monotonic() - t0
            with progress["lock"]:
                progress["done"] += 1
                progress["durations"].append(elapsed)
            print(f"  {worker_tag}Done ({fmt_duration(elapsed)})")
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="Max documents to process")
    parser.add_argument(
        "--workers", type=int, default=1, help="Parallel document workers (default: 1)"
    )
    args = parser.parse_args()

    conn = get_connection()
    conn.autocommit = False
    total = count_pending(conn)
    conn.close()

    if total == 0:
        print("No pending documents to ingest.")
        return

    if args.limit is not None:
        total = min(total, args.limit)

    print(f"Found {total} pending document(s). Workers: {args.workers}")

    progress = {
        "started": 0,
        "done": 0,
        "durations": [],
        "lock": threading.Lock(),
        "limit_sema": threading.BoundedSemaphore(args.limit) if args.limit is not None else None,
    }

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [
            pool.submit(process_worker, i, args, total, progress) for i in range(args.workers)
        ]
        for f in futures:
            f.result()

    print(f"\nFinished. Processed {progress['done']}/{total} document(s).")


if __name__ == "__main__":
    main()
