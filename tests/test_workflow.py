import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

import app as app_module


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(dir=str(Path(__file__).resolve().parent.parent))
        self.addCleanup(self.temp_dir.cleanup)

        self.upload_dir = Path(self.temp_dir.name) / "uploads"
        self.upload_dir.mkdir(parents=True, exist_ok=True)

        self.db_path = Path(self.temp_dir.name) / "test.db"
        app_module.DATABASE_PATH = str(self.db_path)
        app_module.app.config["UPLOAD_FOLDER"] = str(self.upload_dir)
        app_module.init_db()

        self.client = app_module.app.test_client()

    def _create_image(self, name="artifact.png"):
        image = Image.new("RGB", (64, 64), color="blue")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        buffer.seek(0)
        return (buffer, name)

    def test_upload_stores_image_in_session_and_redirects_to_verify(self):
        login_response = self.client.post(
            "/login",
            data={"username": "admin", "password": "admin123"},
            follow_redirects=False,
        )
        self.assertEqual(login_response.status_code, 302)

        self.client.get("/index")
        with self.client.session_transaction() as sess:
            csrf_token = sess.get("csrf_token", "")

        image_buffer, name = self._create_image()
        upload_response = self.client.post(
            "/upload",
            data={"file": (image_buffer, name), "csrf_token": csrf_token},
            content_type="multipart/form-data",
            follow_redirects=False,
        )

        self.assertEqual(upload_response.status_code, 302)
        self.assertEqual(upload_response.headers["Location"], "/verify")

        with self.client.session_transaction() as sess:
            self.assertIn("file_path", sess)
            self.assertTrue(Path(sess["file_path"]).exists())

    def test_missing_upload_redirects_to_index_with_message(self):
        login_response = self.client.post(
            "/login",
            data={"username": "admin", "password": "admin123"},
            follow_redirects=False,
        )
        self.assertEqual(login_response.status_code, 302)

        duplicate_response = self.client.get("/duplicate", follow_redirects=False)
        self.assertEqual(duplicate_response.status_code, 302)
        self.assertEqual(duplicate_response.headers["Location"], "/index")


if __name__ == "__main__":
    unittest.main()
