import hashlib
import io
from functools import lru_cache
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import qrcode
from flask import Flask, abort, render_template, request, send_file, url_for
from waitress import serve

PORT = 8765
LIMIT = 32 * 1024 * 1024
EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}
conversion = threading.Lock()


def convert(source, edge=1920):
    try:
        worker = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("resize.py")), str(edge)],
            stdin=source, stdout=subprocess.PIPE, timeout=90,
            env={**os.environ, "MALLOC_ARENA_MAX": "1"},
        )
    except subprocess.TimeoutExpired:
        abort(422)
    if worker.returncode or not worker.stdout:
        abort(422)
    return worker.stdout


def address():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 80))
            return sock.getsockname()[0]
    except OSError:
        return socket.gethostname().split(".")[0] + ".local"


def create_app(folder, token, seconds=15):
    folder.mkdir(parents=True, exist_ok=True)
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = LIMIT

    def check_key():
        if not secrets.compare_digest(request.headers.get("X-Key", "").encode(), token.encode()):
            abort(403)

    @app.before_request
    def local_display():
        if request.endpoint in {"gallery", "thumb"} and "X-Key" in request.headers:
            return check_key()
        if request.endpoint in {"upload", "receive"}:
            return
        if request.remote_addr != "127.0.0.1" or request.host != f"127.0.0.1:{PORT}":
            abort(403)

    @app.get("/")
    def display():
        return render_template("display.html", seconds=seconds)

    def files():
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() not in EXTENSIONS or path.is_symlink() or not path.is_file():
                continue
            try:
                version = path.stat().st_mtime_ns
            except FileNotFoundError:
                continue
            yield path, version

    @app.get("/state")
    def state():
        photos = [url_for("photo", name=p.name, v=v) for p, v in files()]
        return dict(photos=photos, qr=url_for("qr", ip=address()))

    def gallery_items():
        for path, version in files():
            uid = hashlib.sha256(f"{path.name}:{version}".encode()).hexdigest()
            yield uid, (path, version)

    @app.get("/gallery")
    def gallery():
        return {"items": list(dict(gallery_items()))[::-1]}, {"Cache-Control": "no-store"}

    @lru_cache(maxsize=48)
    def thumbnail(path, version):
        with path.open("rb") as source:
            return convert(source, 256)

    @app.get("/thumb/<uid>")
    def thumb(uid):
        item = dict(gallery_items()).get(uid)
        if item is None:
            abort(404)
        with conversion:
            data = thumbnail(*item)
        return data, {"Content-Type": "image/jpeg", "Cache-Control": "private, no-store"}

    @app.get("/qr")
    def qr():
        data = io.BytesIO()
        qrcode.make(f"http://{address()}:{PORT}/send#{token}").save(data, "PNG")
        data.seek(0)
        return send_file(data, mimetype="image/png", max_age=0)

    @app.get("/photo/<name>")
    def photo(name):
        path = folder / name
        if path.suffix.lower() not in EXTENSIONS or path.is_symlink() or not path.is_file():
            abort(404)
        with conversion, path.open("rb") as source:
            data = io.BytesIO(convert(source))
        return send_file(data, mimetype="image/jpeg", max_age=3600)

    @app.get("/send")
    def upload():
        return render_template("send.html")

    @app.post("/send")
    def receive():
        check_key()
        with conversion:
            if shutil.disk_usage(folder).free < 128 * 1024 * 1024:
                return "Low storage", 507
            with tempfile.TemporaryFile(dir=folder) as source:
                shutil.copyfileobj(request.stream, source)
                source.seek(0)
                data = convert(source)
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
                path = Path(tmp.name)
            try:
                path.write_bytes(data)
                path.replace(folder / f"{time.time_ns()}-{secrets.token_hex(4)}.jpg")
            finally:
                path.unlink(missing_ok=True)
        return "", 204

    return app


if __name__ == "__main__":
    config = Path.home() / ".config/pi-photo-frame"
    config.mkdir(parents=True, exist_ok=True, mode=0o700)
    key = config / "key"
    if not key.exists():
        key.write_text(secrets.token_urlsafe(24))
    token = key.read_text().strip()
    if len(token) < 24:
        raise ValueError("Invalid key")
    folder = Path(os.environ.get("FRAME_DIR", Path.home() / "Pictures/Frame"))
    app = create_app(folder, token, max(2, int(os.getenv("FRAME_SECONDS", "15"))))
    serve(app, host="0.0.0.0", port=PORT, max_request_body_size=LIMIT + 1)
