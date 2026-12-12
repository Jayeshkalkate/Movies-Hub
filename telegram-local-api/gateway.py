"""Private asynchronous download gateway for Telegram Local Bot API.

MoviesHub asks this service to prepare a Telegram file in the background.
The official Local Bot API writes the file into the persistent data directory;
this gateway then serves the prepared file in bounded chunks with HTTP Range
support. The whole file is never buffered in application memory.
"""

from __future__ import annotations

import hmac
import json
import mimetypes
import os
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import formatdate, parsedate_to_datetime
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import requests

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"].strip()
SHARED_SECRET = os.environ["GATEWAY_SHARED_SECRET"].strip()
BOT_API_URL = os.getenv("BOT_API_URL", "http://127.0.0.1:8081").rstrip("/")
DATA_DIR = Path(os.getenv("BOT_API_DATA_DIR", "/var/lib/telegram-bot-api")).resolve()
PORT = int(os.getenv("PORT", "10000"))
GET_FILE_TIMEOUT = float(os.getenv("GET_FILE_TIMEOUT_SECONDS", "21600"))
MAX_PARALLEL_DOWNLOADS = max(1, int(os.getenv("MAX_PARALLEL_DOWNLOADS", "2")))
MAX_ACTIVE_JOBS = max(MAX_PARALLEL_DOWNLOADS, int(os.getenv("MAX_ACTIVE_DOWNLOAD_JOBS", "30")))
# Cache retention is age-based, never a per-file size limit. A prepared file
# remains available after the progress tab closes, then expires to free disk.
DOWNLOAD_CACHE_TTL_SECONDS = max(3600, int(os.getenv("DOWNLOAD_CACHE_TTL_SECONDS", "86400")))
CLEANUP_INTERVAL_SECONDS = max(300, int(os.getenv("CLEANUP_INTERVAL_SECONDS", "900")))
CHUNK_SIZE = 1024 * 1024
JOBS_FILE = DATA_DIR / ".movieshub-download-jobs.json"
JOBS_LOCK = threading.RLock()
ACTIVE_STREAMS_LOCK = threading.Lock()
ACTIVE_STREAMS: dict[str, int] = {}
JOBS: dict[str, dict] = {}
EXECUTOR = ThreadPoolExecutor(
    max_workers=MAX_PARALLEL_DOWNLOADS,
    thread_name_prefix="telegram-file-prepare",
)
JOB_ID_RE = re.compile(r"^[a-f0-9-]{36}$")

if not BOT_TOKEN or not SHARED_SECRET:
    raise RuntimeError("TELEGRAM_BOT_TOKEN and GATEWAY_SHARED_SECRET are required")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _inside_data_dir(file_path: str) -> Path | None:
    candidate = Path(file_path).resolve()
    try:
        candidate.relative_to(DATA_DIR)
    except ValueError:
        return None
    return candidate


def _parse_range(range_header: str | None, size: int) -> tuple[int, int, bool]:
    """Return (start, end, partial); reject malformed or multi-range requests."""
    if not range_header:
        return 0, max(0, size - 1), False
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
    if not match or size <= 0:
        raise ValueError("invalid_range")
    first, last = match.groups()
    if not first and not last:
        raise ValueError("invalid_range")
    if not first:
        suffix = int(last)
        if suffix <= 0:
            raise ValueError("invalid_range")
        start = max(0, size - suffix)
        end = size - 1
    else:
        start = int(first)
        end = min(int(last), size - 1) if last else size - 1
    if start >= size or start > end:
        raise ValueError("invalid_range")
    return start, end, True


def _persist_jobs_locked() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary = JOBS_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(JOBS, separators=(",", ":")), encoding="utf-8")
    os.replace(temporary, JOBS_FILE)


def _trim_old_jobs_locked() -> None:
    """Prune only metadata whose media files have already been expired.

    Never drop a ready/failed job that still references files: doing so would
    orphan cached multi-GB files and bypass the age-based disk cleanup.
    """
    if len(JOBS) <= 1000:
        return
    removable = [
        job_id for job_id, job in sorted(
            JOBS.items(),
            key=lambda item: item[1].get("updated_at", ""),
        )
        if job.get("status") == "expired" and not _job_paths(job)
    ]
    excess = max(0, len(JOBS) - 1000)
    for job_id in removable[:excess]:
        JOBS.pop(job_id, None)


def _set_job(job_id: str, **changes) -> None:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        job.update(changes)
        job["updated_at"] = _now()
        _trim_old_jobs_locked()
        _persist_jobs_locked()


def _public_job(job: dict) -> dict:
    return {
        "status": job.get("status", "failed"),
        "size_bytes": job.get("size_bytes"),
        "file_name": job.get("file_name"),
        "part_count": len(job.get("file_paths") or ([job.get("file_path")] if job.get("file_path") else [])),
        "error": job.get("error"),
        "updated_at": job.get("updated_at"),
    }


def _job_paths(job: dict) -> list[str]:
    paths = job.get("file_paths")
    if isinstance(paths, list) and paths:
        return [str(value) for value in paths if value]
    legacy = job.get("file_path")
    return [str(legacy)] if legacy else []


def _job_file_ids(job: dict) -> list[str]:
    file_ids = job.get("file_ids")
    if isinstance(file_ids, list) and file_ids:
        return [str(value) for value in file_ids]
    legacy = job.get("file_id")
    return [str(legacy)] if legacy else []


def _prepare_job(job_id: str) -> None:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        file_ids = _job_file_ids(job)
    _set_job(job_id, status="preparing", error=None, file_paths=[])

    prepared_paths: list[Path] = []
    try:
        for part_number, file_id in enumerate(file_ids, start=1):
            response = requests.get(
                f"{BOT_API_URL}/bot{BOT_TOKEN}/getFile",
                params={"file_id": file_id},
                timeout=(10, GET_FILE_TIMEOUT),
            )
            response.raise_for_status()
            payload = response.json()
            if not payload.get("ok"):
                raise RuntimeError("telegram_file_unavailable")

            file_path = (payload.get("result") or {}).get("file_path")
            if not file_path or not os.path.isabs(file_path):
                raise RuntimeError("local_file_path_missing")
            local_path = _inside_data_dir(file_path)
            if local_path is None or not local_path.is_file():
                raise RuntimeError("local_file_not_found")
            prepared_paths.append(local_path)
            _set_job(job_id, file_paths=[str(value) for value in prepared_paths])

        total_size = sum(path.stat().st_size for path in prepared_paths)
        first_name = prepared_paths[0].name if prepared_paths else "download.bin"
        _set_job(
            job_id,
            status="ready",
            file_paths=[str(value) for value in prepared_paths],
            file_path=str(prepared_paths[0]) if len(prepared_paths) == 1 else None,
            size_bytes=total_size,
            file_name=first_name,
            part_count=len(prepared_paths),
            completed_at=_now(),
            error=None,
        )
        print(f"[download-gateway] job ready id={job_id} parts={len(prepared_paths)} bytes={total_size}", flush=True)
    except requests.RequestException as exc:
        _set_job(
            job_id, status="failed", file_paths=[str(value) for value in prepared_paths],
            completed_at=_now(), error="telegram_api_unavailable",
        )
        print(
            f"[download-gateway] job failed id={job_id} error={type(exc).__name__}",
            flush=True,
        )
    except Exception as exc:  # noqa: BLE001 - do not log file IDs or API secrets
        error_code = str(exc) if str(exc) in {
            "telegram_file_unavailable",
            "local_file_path_missing",
            "local_file_not_found",
        } else "file_prepare_failed"
        _set_job(
            job_id, status="failed", file_paths=[str(value) for value in prepared_paths],
            completed_at=_now(), error=error_code,
        )
        print(
            f"[download-gateway] job failed id={job_id} error={type(exc).__name__}",
            flush=True,
        )


def _load_and_recover_jobs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        if JOBS_FILE.is_file():
            loaded = json.loads(JOBS_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                for job_id, job in loaded.items():
                    if JOB_ID_RE.fullmatch(job_id) and isinstance(job, dict):
                        JOBS[job_id] = job
    except Exception as exc:  # noqa: BLE001
        print(f"[download-gateway] job store could not be read ({type(exc).__name__})", flush=True)

    recover: list[str] = []
    with JOBS_LOCK:
        for job_id, job in JOBS.items():
            status = job.get("status")
            raw_paths = _job_paths(job)
            paths = [_inside_data_dir(value) for value in raw_paths]
            cache_missing = not paths or any(path is None or not path.is_file() for path in paths)
            if status in {"queued", "preparing"} or (status == "ready" and cache_missing):
                job.update(
                    status="queued", file_path=None, file_paths=[],
                    size_bytes=None, error=None, updated_at=_now(),
                )
                recover.append(job_id)
        _trim_old_jobs_locked()
        _persist_jobs_locked()

    for job_id in recover:
        EXECUTOR.submit(_prepare_job, job_id)
    if recover:
        print(f"[download-gateway] recovered {len(recover)} download job(s)", flush=True)


def _queue_job(file_ids: list[str]) -> str:
    _cleanup_expired_jobs()
    normalized = [str(value).strip() for value in file_ids if str(value).strip()]
    if not normalized or len(normalized) > 50 or len(normalized) != len(set(normalized)):
        raise ValueError("invalid_file_ids")
    with JOBS_LOCK:
        # Reuse an in-flight or already prepared copy for the same ordered
        # collection of Telegram file IDs. No multi-GB transfer is repeated on retry.
        for existing_id, existing in sorted(
            JOBS.items(),
            key=lambda item: item[1].get("updated_at", ""),
            reverse=True,
        ):
            if _job_file_ids(existing) != normalized:
                continue
            status = existing.get("status")
            existing_paths = [_inside_data_dir(value) for value in _job_paths(existing)]
            if status in {"queued", "preparing"} or (
                status == "ready" and existing_paths and all(path is not None and path.is_file() for path in existing_paths)
            ):
                return existing_id

        active = sum(
            1 for job in JOBS.values()
            if job.get("status") in {"queued", "preparing"}
        )
        if active >= MAX_ACTIVE_JOBS:
            raise OverflowError("download_queue_full")
        job_id = str(uuid.uuid4())
        JOBS[job_id] = {
            "file_ids": normalized,
            "status": "queued",
            "file_path": None,
            "file_paths": [],
            "size_bytes": None,
            "file_name": None,
            "error": None,
            "created_at": _now(),
            "updated_at": _now(),
        }
        _trim_old_jobs_locked()
        _persist_jobs_locked()
    EXECUTOR.submit(_prepare_job, job_id)
    return job_id


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "MoviesHubPrivateDownloadGateway/2.0"

    def log_message(self, fmt: str, *args) -> None:
        # Never log file IDs, bot tokens, request bodies, or Authorization data.
        print("[download-gateway] " + (fmt % args), flush=True)

    def _authorized(self) -> bool:
        supplied = self.headers.get("Authorization", "")
        return hmac.compare_digest(supplied, f"Bearer {SHARED_SECRET}")

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/healthz":
            self._json(200, {"status": "ok"})
            return
        if path == "/readyz":
            try:
                result = requests.get(
                    f"{BOT_API_URL}/bot{BOT_TOKEN}/getMe", timeout=(3, 8)
                ).json()
                ready = bool(result.get("ok"))
            except Exception:
                ready = False
            self._json(200 if ready else 503, {"status": "ready" if ready else "not_ready"})
            return

        match = re.fullmatch(r"/v1/download/jobs/([a-f0-9-]{36})(/file)?", path)
        if not match:
            self._json(404, {"error": "not_found"})
            return
        if not self._authorized():
            self._json(401, {"error": "unauthorized"})
            return
        job_id, file_suffix = match.groups()
        with JOBS_LOCK:
            job = JOBS.get(job_id)
            snapshot = dict(job) if job else None
        if not snapshot:
            self._json(404, {"error": "download_job_not_found"})
            return
        if not file_suffix:
            self._json(200, _public_job(snapshot))
            return
        if snapshot.get("status") != "ready":
            self._json(409, {"error": "download_not_ready", "status": snapshot.get("status")})
            return
        raw_paths = _job_paths(snapshot)
        local_paths = [_inside_data_dir(value) for value in raw_paths]
        if not local_paths or any(path is None or not path.is_file() for path in local_paths):
            self._json(404, {"error": "local_file_not_found"})
            return
        self._stream_paths([path for path in local_paths if path is not None])

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path not in {"/v1/download/jobs", "/v1/download"}:
            self._json(404, {"error": "not_found"})
            return
        if not self._authorized():
            self._json(401, {"error": "unauthorized"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 16_384:
                self._json(400, {"error": "invalid_request"})
                return
            payload = json.loads(self.rfile.read(length))
            requested_ids = payload.get("file_ids")
            if requested_ids is None:
                requested_ids = [payload.get("file_id", "")]
            if not isinstance(requested_ids, list):
                self._json(400, {"error": "invalid_file_ids"})
                return
            file_ids = [str(value).strip() for value in requested_ids if str(value).strip()]
            if (
                not file_ids
                or len(file_ids) > 50
                or len(file_ids) != len(set(file_ids))
                or any(len(value) > 4096 or any(char.isspace() for char in value) for value in file_ids)
            ):
                self._json(400, {"error": "invalid_file_ids"})
                return
        except (ValueError, TypeError, json.JSONDecodeError):
            self._json(400, {"error": "invalid_request"})
            return

        if path == "/v1/download/jobs":
            try:
                job_id = _queue_job(file_ids)
            except OverflowError:
                self._json(429, {"error": "download_queue_full", "retryable": True})
                return
            self._json(202, {"job_id": job_id, "status": "queued"})
            return

        # Backwards-compatible synchronous stream endpoint for older deploys.
        if len(file_ids) > 1:
            self._json(400, {"error": "multi_part_download_requires_background_job"})
            return
        self._stream_file(file_ids[0])

    def _stream_file(self, file_id: str) -> None:
        try:
            metadata_response = requests.get(
                f"{BOT_API_URL}/bot{BOT_TOKEN}/getFile",
                params={"file_id": file_id},
                timeout=(10, GET_FILE_TIMEOUT),
            )
            metadata_response.raise_for_status()
            payload = metadata_response.json()
        except requests.RequestException:
            self._json(502, {"error": "telegram_api_unavailable", "retryable": True})
            return
        except (ValueError, json.JSONDecodeError):
            self._json(502, {"error": "invalid_telegram_response", "retryable": True})
            return
        if not payload.get("ok"):
            self._json(404, {"error": "telegram_file_unavailable", "retryable": False})
            return
        file_path = (payload.get("result") or {}).get("file_path")
        if not file_path or not os.path.isabs(file_path):
            self._json(502, {"error": "local_file_path_missing", "retryable": False})
            return
        local_path = _inside_data_dir(file_path)
        if local_path is None or not local_path.is_file():
            self._json(404, {"error": "local_file_not_found", "retryable": True})
            return
        self._stream_path(local_path)

    def _stream_path(self, local_path: Path) -> None:
        self._stream_paths([local_path])

    def _stream_paths(self, local_paths: list[Path]) -> None:
        """Stream one or more byte-split parts as one file, including global Range offsets."""
        unique_paths = list(dict.fromkeys(local_paths))
        stream_keys = [str(path) for path in unique_paths]
        with ACTIVE_STREAMS_LOCK:
            for stream_key in stream_keys:
                ACTIVE_STREAMS[stream_key] = ACTIVE_STREAMS.get(stream_key, 0) + 1
        try:
            try:
                stat_results = [path.stat() for path in local_paths]
                sizes = [item.st_size for item in stat_results]
                total_size = sum(sizes)
                validator_seed = "|".join(
                    f"{item.st_dev}:{item.st_ino}:{item.st_size}:{item.st_mtime_ns}"
                    for item in stat_results
                )
                etag = f'"{sha256(validator_seed.encode("ascii")).hexdigest()}"'
                last_modified = formatdate(
                    max((item.st_mtime for item in stat_results), default=time.time()),
                    usegmt=True,
                )
                range_header = self.headers.get("Range")
                if_range = self.headers.get("If-Range")
                if if_range:
                    if if_range.startswith('"'):
                        if if_range != etag:
                            range_header = None
                    else:
                        try:
                            if_range_date = parsedate_to_datetime(if_range)
                            last_modified_date = parsedate_to_datetime(last_modified)
                            if last_modified_date > if_range_date:
                                range_header = None
                        except (TypeError, ValueError, OverflowError):
                            range_header = None
                start, end, partial = _parse_range(range_header, total_size)
            except ValueError:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{total_size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            except OSError:
                self._json(404, {"error": "local_file_not_found", "retryable": True})
                return

            length = max(0, end - start + 1) if total_size else 0
            source_name = local_paths[0].name.encode("ascii", "ignore").decode("ascii")
            content_type = mimetypes.guess_type(source_name)[0] or "application/octet-stream"
            self.send_response(206 if partial else 200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("ETag", etag)
            self.send_header("Last-Modified", last_modified)
            self.send_header("Cache-Control", "private, no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if source_name:
                self.send_header("X-Source-File-Name", source_name)
            if partial:
                self.send_header("Content-Range", f"bytes {start}-{end}/{total_size}")
            self.end_headers()

            try:
                global_offset = 0
                remaining_total = length
                for path, part_size in zip(local_paths, sizes):
                    part_start_global = global_offset
                    part_end_global = global_offset + part_size - 1
                    global_offset += part_size
                    if remaining_total <= 0:
                        break
                    overlap_start = max(start, part_start_global)
                    overlap_end = min(end, part_end_global)
                    if overlap_start > overlap_end:
                        continue
                    local_start = overlap_start - part_start_global
                    bytes_to_send = overlap_end - overlap_start + 1
                    with path.open("rb") as file_handle:
                        file_handle.seek(local_start)
                        while bytes_to_send > 0:
                            chunk = file_handle.read(min(CHUNK_SIZE, bytes_to_send))
                            if not chunk:
                                return
                            self.wfile.write(chunk)
                            bytes_to_send -= len(chunk)
                            remaining_total -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                # The prepared parts remain cached; the browser can resume with Range.
                return
            except OSError:
                return
        finally:
            with ACTIVE_STREAMS_LOCK:
                for stream_key in stream_keys:
                    count = ACTIVE_STREAMS.get(stream_key, 0) - 1
                    if count > 0:
                        ACTIVE_STREAMS[stream_key] = count
                    else:
                        ACTIVE_STREAMS.pop(stream_key, None)



def _cleanup_expired_jobs() -> None:
    """Delete expired prepared parts, but never files being streamed or shared.

    Retention is age-based. The service intentionally has no per-file or
    combined-download byte ceiling.
    """
    now = datetime.now(timezone.utc)
    with JOBS_LOCK:
        candidates = [
            (job_id, _job_paths(job), job.get("completed_at"))
            for job_id, job in JOBS.items()
            if job.get("status") in {"ready", "failed"} and _job_paths(job) and job.get("completed_at")
        ]

    removed_jobs = 0
    for job_id, raw_paths, completed_at in candidates:
        try:
            completed = datetime.fromisoformat(completed_at)
            if completed.tzinfo is None:
                completed = completed.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        if (now - completed).total_seconds() < DOWNLOAD_CACHE_TTL_SECONDS:
            continue

        local_paths = [_inside_data_dir(value) for value in raw_paths]
        safe_paths = [path for path in local_paths if path is not None]
        if len(safe_paths) != len(raw_paths):
            continue
        stream_keys = [str(path) for path in dict.fromkeys(safe_paths)]
        # Keep the active-stream lock while checking references and unlinking.
        with ACTIVE_STREAMS_LOCK:
            if any(ACTIVE_STREAMS.get(key, 0) for key in stream_keys):
                continue
            with JOBS_LOCK:
                current = JOBS.get(job_id)
                if not current or current.get("status") not in {"ready", "failed"} or _job_paths(current) != raw_paths:
                    continue
                for local_path in dict.fromkeys(safe_paths):
                    shared = any(
                        other_id != job_id
                        and other.get("status") != "expired"
                        and str(local_path) in _job_paths(other)
                        for other_id, other in JOBS.items()
                    )
                    if not shared:
                        try:
                            local_path.unlink(missing_ok=True)
                        except OSError:
                            continue
                current.update(
                    status="expired", file_path=None, file_paths=[],
                    size_bytes=None, error="download_cache_expired", updated_at=_now(),
                )
                _persist_jobs_locked()
                removed_jobs += 1
    if removed_jobs:
        print(f"[download-gateway] expired {removed_jobs} prepared download job(s)", flush=True)



def _cache_cleanup_loop() -> None:
    while True:
        time.sleep(CLEANUP_INTERVAL_SECONDS)
        try:
            _cleanup_expired_jobs()
        except Exception as exc:  # noqa: BLE001
            print(f"[download-gateway] cache cleanup failed ({type(exc).__name__})", flush=True)


def main() -> None:
    _load_and_recover_jobs()
    _cleanup_expired_jobs()
    threading.Thread(
        target=_cache_cleanup_loop,
        name="download-cache-cleanup",
        daemon=True,
    ).start()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.daemon_threads = True
    print(
        f"MoviesHub private download gateway listening on 0.0.0.0:{PORT}; "
        f"local Bot API at {BOT_API_URL}; persistent data directory {DATA_DIR}; "
        f"prepare workers={MAX_PARALLEL_DOWNLOADS}; active job limit={MAX_ACTIVE_JOBS}; "
        f"cache retention={DOWNLOAD_CACHE_TTL_SECONDS}s",
        flush=True,
    )
    server.serve_forever(poll_interval=0.5)


if __name__ == "__main__":
    main()
