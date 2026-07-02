import os
import tempfile
import unittest

from security_utils import get_session_user_id, safe_thread_id, safe_upload_filename


class SecurityUtilsTest(unittest.TestCase):
    def test_get_session_user_id_requires_logged_in_email(self):
        self.assertIsNone(get_session_user_id({}))
        self.assertEqual(get_session_user_id({"email": "user@example.com"}), "user@example.com")

    def test_safe_thread_id_falls_back_to_default(self):
        self.assertEqual(safe_thread_id(None), "default")
        self.assertEqual(safe_thread_id(""), "default")
        self.assertEqual(safe_thread_id("../other user/thread"), "other-user-thread")

    def test_safe_upload_filename_removes_path_traversal(self):
        with tempfile.TemporaryDirectory() as upload_dir:
            storage_name, storage_path = safe_upload_filename("../../secret.pdf", upload_dir)

            self.assertTrue(storage_name.endswith(".pdf"))
            self.assertNotIn("..", storage_name)
            self.assertEqual(os.path.dirname(storage_path), os.path.abspath(upload_dir))

    def test_safe_upload_filename_keeps_useful_unicode_name(self):
        with tempfile.TemporaryDirectory() as upload_dir:
            storage_name, _ = safe_upload_filename("研究 报告.pdf", upload_dir)

            self.assertIn("研究-报告", storage_name)
            self.assertTrue(storage_name.endswith(".pdf"))


if __name__ == "__main__":
    unittest.main()
