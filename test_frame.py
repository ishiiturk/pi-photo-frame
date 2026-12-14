import io
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from PIL import Image
from frame import create_app
from resize import read_photo

LOCAL = "http://127.0.0.1:8765"


class FrameTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.client = create_app(self.folder, "secret").test_client()

    def get(self, url):
        return self.client.get(url, base_url=LOCAL)

    def send(self, data):
        return self.client.post("/send", data=data, headers={"X-Key": "secret"})

    def test_access(self):
        self.assertEqual(self.client.get("/send").status_code, 200)
        self.assertEqual(self.client.post("/send", data=b"x").status_code, 403)
        for url in ["/state", "/qr", "/", "/photo/x.jpg"]:
            self.assertEqual(self.client.get(url, base_url=LOCAL,
                environ_overrides={"REMOTE_ADDR": "192.168.1.15"}).status_code, 403)
        self.assertEqual(self.get("/").status_code, 200)
        self.assertEqual(self.get("/qr").mimetype, "image/png")

    def test_heic(self):
        data = io.BytesIO()
        Image.new("RGB", (120, 160)).save(data, "HEIF")
        self.assertEqual(self.send(data.getvalue()).status_code, 204)
        url, = self.get("/state").json["photos"]
        self.assertEqual(Image.open(io.BytesIO(self.get(url).data)).size, (120, 160))

    def test_rotation(self):
        data = io.BytesIO()
        exif = Image.Exif()
        exif[274] = 6
        Image.new("RGB", (400, 200)).save(data, "JPEG", exif=exif)
        self.assertEqual(read_photo(data, (100, 100)).size, (50, 100))
        self.assertEqual(self.send(data.getvalue()).status_code, 204)
        with Image.open(next(self.folder.iterdir())) as photo:
            self.assertEqual(photo.size, (200, 400))
            self.assertFalse(photo.getexif())

    def test_files(self):
        self.assertEqual(self.send(b"invalid").status_code, 422)
        self.assertEqual(list(self.folder.iterdir()), [])
        for name in ["b.JPG", "a.png", "ignore.txt"]:
            (self.folder / name).write_bytes(b"bad")
        urls = self.get("/state").json["photos"]
        self.assertEqual([u.split("?")[0] for u in urls], ["/photo/a.png", "/photo/b.JPG"])
        self.assertEqual(self.get(urls[0]).status_code, 422)

    def test_worker_failure_then_retry(self):
        data = io.BytesIO()
        Image.new("RGB", (4032, 3024)).save(data, "JPEG")
        with patch("frame.subprocess.run") as run:
            run.return_value.returncode = -9
            self.assertEqual(self.send(data.getvalue()).status_code, 422)
        self.assertEqual(self.send(data.getvalue()).status_code, 204)
        path, = self.folder.iterdir()
        with Image.open(path) as photo:
            self.assertEqual(photo.size, (1920, 1440))

    def test_low_storage(self):
        with patch("frame.shutil.disk_usage") as usage:
            usage.return_value.free = 1024
            self.assertEqual(self.send(b"x").status_code, 507)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_gallery(self):
        photo = self.folder / "private.jpg"
        Image.new("RGB", (1024, 512)).save(photo)
        remote = {"REMOTE_ADDR": "192.168.1.15"}
        headers = {"X-Key": "secret"}
        self.assertEqual(self.client.get("/gallery", environ_overrides=remote).status_code, 403)
        items = self.client.get("/gallery", headers=headers, environ_overrides=remote).json["items"]
        self.assertEqual(items, self.get("/gallery").json["items"])
        url = "/thumb/" + items[0]
        self.assertEqual(self.client.get(url, environ_overrides=remote).status_code, 403)
        response = self.client.get(url, headers=headers, environ_overrides=remote)
        self.assertEqual(Image.open(io.BytesIO(response.data)).size, (256, 128))
        photo.unlink()
        self.assertEqual(self.get(url).status_code, 404)
