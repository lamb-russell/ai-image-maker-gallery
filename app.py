"""Local web app that generates images via Ollama's z-image-turbo and shows them in a gallery."""

import json
import re
import subprocess
import threading
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).parent
GALLERY = ROOT / "gallery"
GALLERY.mkdir(exist_ok=True)
METADATA = GALLERY / "metadata.json"
INDEX_HTML = ROOT / "index.html"

MODEL = "x/z-image-turbo"
HOST = "127.0.0.1"
PORT = 8000
GEN_TIMEOUT_SEC = 600

JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()

FILENAME_TS_RE = re.compile(r"-\d{8}-\d{6}$")


def load_metadata() -> list[dict]:
    if not METADATA.exists():
        return []
    try:
        return json.loads(METADATA.read_text())
    except json.JSONDecodeError:
        return []


def save_metadata(items: list[dict]) -> None:
    METADATA.write_text(json.dumps(items, indent=2))


def list_gallery() -> list[dict]:
    items = load_metadata()
    known = {it["filename"] for it in items}
    for png in GALLERY.glob("*.png"):
        if png.name in known:
            continue
        stem = FILENAME_TS_RE.sub("", png.stem)
        items.append({
            "filename": png.name,
            "prompt": stem.replace("-", " "),
            "created_at": datetime.fromtimestamp(png.stat().st_mtime).isoformat(timespec="seconds"),
        })
    items.sort(key=lambda it: it.get("created_at", ""), reverse=True)
    return items


def run_generation(job_id: str, prompt: str) -> None:
    before = {p.name for p in GALLERY.glob("*.png")}
    try:
        result = subprocess.run(
            ["ollama", "run", MODEL, prompt],
            cwd=GALLERY,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=GEN_TIMEOUT_SEC,
        )
    except FileNotFoundError:
        return _fail(job_id, "ollama is not installed or not on PATH")
    except subprocess.TimeoutExpired:
        return _fail(job_id, f"generation timed out after {GEN_TIMEOUT_SEC}s")

    if result.returncode != 0:
        err = (result.stderr or b"").decode("utf-8", "replace").strip()
        return _fail(job_id, err[-400:] or f"ollama exited with code {result.returncode}")

    after = {p.name for p in GALLERY.glob("*.png")}
    new = sorted(after - before)
    if not new:
        return _fail(job_id, "ollama finished but no image file appeared")

    filename = new[-1]
    item = {
        "filename": filename,
        "prompt": prompt,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    items = load_metadata()
    items.append(item)
    save_metadata(items)
    with JOBS_LOCK:
        JOBS[job_id].update(
            status="done",
            filename=filename,
            finished_at=item["created_at"],
        )


def _fail(job_id: str, message: str) -> None:
    with JOBS_LOCK:
        JOBS[job_id].update(
            status="error",
            error=message,
            finished_at=datetime.now().isoformat(timespec="seconds"),
        )


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, status: int, content_type: str, body: bytes, cache: bool = False) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if cache:
            self.send_header("Cache-Control", "public, max-age=3600")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            self._send_bytes(200, "text/html; charset=utf-8", INDEX_HTML.read_bytes())
        elif path == "/api/gallery":
            self._send_json(200, {"items": list_gallery()})
        elif path.startswith("/api/job/"):
            job_id = path.rsplit("/", 1)[-1]
            with JOBS_LOCK:
                job = JOBS.get(job_id)
            if job is None:
                self._send_json(404, {"error": "unknown job"})
            else:
                self._send_json(200, job)
        elif path.startswith("/gallery/"):
            name = Path(path[len("/gallery/"):]).name
            file = GALLERY / name
            if not file.is_file() or file.suffix.lower() != ".png":
                self.send_error(404)
                return
            self._send_bytes(200, "image/png", file.read_bytes(), cache=True)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/api/generate":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        try:
            data = json.loads(self.rfile.read(length))
        except json.JSONDecodeError:
            return self._send_json(400, {"error": "invalid json"})

        prompt = (data.get("prompt") or "").strip()
        if not prompt:
            return self._send_json(400, {"error": "please type something to draw"})
        if len(prompt) > 500:
            return self._send_json(400, {"error": "prompt too long (max 500 characters)"})

        job_id = uuid.uuid4().hex[:12]
        with JOBS_LOCK:
            JOBS[job_id] = {
                "id": job_id,
                "status": "running",
                "prompt": prompt,
                "started_at": datetime.now().isoformat(timespec="seconds"),
            }
        threading.Thread(target=run_generation, args=(job_id, prompt), daemon=True).start()
        self._send_json(202, {"job_id": job_id})


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://{HOST}:{PORT}"
    print(f"\n  Picture Maker is running.\n  Open {url} in your browser.\n  Press Ctrl-C to stop.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Stopping.")
        server.shutdown()


if __name__ == "__main__":
    main()
