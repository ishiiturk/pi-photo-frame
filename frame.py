import io
import os
import secrets
import socket
import tempfile
import threading
import time
from pathlib import Path

import qrcode
from flask import Flask, abort, render_template, request, send_file, url_for
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from waitress import serve

register_heif_opener()
PORT = 8765
LIMIT = 32 * 1024 * 1024
FORMATS = ("JPEG", "PNG", "HEIF", "WEBP")
EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}
conversion = threading.Lock()


def read_photo(source, size):
    with Image.open(source, formats=FORMATS) as photo:
        if photo.width * photo.height > 52_000_000:
            raise ValueError("Too many pixels")
        photo.draft("RGB", size)
        photo.thumbnail(size, Image.Resampling.LANCZOS)
        result = ImageOps.exif_transpose(photo).convert("RGB")
        result.info.clear()
        return result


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

    @app.before_request
    def local_display():
        if request.endpoint in {"upload", "receive"}:
            return
        if request.remote_addr != "127.0.0.1" or request.host != f"127.0.0.1:{PORT}":
            abort(403)

    @app.get("/")
    def display():
        return render_template("display.html", seconds=seconds)

    @app.get("/state")
    def state():
        photos = []
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() not in EXTENSIONS or path.is_symlink() or not path.is_file():
                continue
            try:
                version = path.stat().st_mtime_ns
            except FileNotFoundError:
                continue
            photos.append(url_for("photo", name=path.name, v=version))
        return dict(photos=photos, qr=url_for("qr", ip=address()))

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
        data = io.BytesIO()
        try:
            with conversion:
                read_photo(path, (3840, 3840)).save(data, "JPEG", quality=92)
        except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
            abort(422)
        data.seek(0)
        return send_file(data, mimetype="image/jpeg", max_age=3600)

    @app.get("/send")
    def upload():
        return render_template("send.html")

    @app.post("/send")
    def receive():
        if not secrets.compare_digest(request.headers.get("X-Key", "").encode(), token.encode()):
            abort(403)
        with conversion:
            try:
                image = read_photo(io.BytesIO(request.get_data(cache=False)), (4096, 4096))
            except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
                abort(422)
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
                path = Path(tmp.name)
            try:
                image.save(path, "JPEG", quality=94)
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
