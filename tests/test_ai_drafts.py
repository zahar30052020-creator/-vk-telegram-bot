import os
import tempfile
import unittest
from unittest.mock import patch

import platform_core


class AIDraftStorageTests(unittest.TestCase):
    def setUp(self):
        self.db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db.close()
        self.env = patch.dict(os.environ, {
            "PLATFORM_DB_PATH": self.db.name,
        })
        self.env.start()
        os.environ.pop("DATABASE_URL", None)
        platform_core.init_platform_db()
        with platform_core.connect() as conn:
            cur = conn.execute(
                "INSERT INTO platform_users(channel, channel_user_id, role) VALUES (?, ?, ?)",
                ("web", "ai-draft-test", "candidate"),
            )
            self.user_id = cur.lastrowid

    def tearDown(self):
        self.env.stop()
        try:
            os.unlink(self.db.name)
        except FileNotFoundError:
            pass

    def test_draft_is_private_to_user_and_role(self):
        payload = {"skills_text": "Работа с клиентами", "experience_text": "2 года"}
        platform_core.save_ai_draft(self.user_id, "candidate", payload)
        self.assertEqual(
            platform_core.get_ai_draft(self.user_id, "candidate"),
            {"role": "candidate", "data": payload},
        )
        self.assertIsNone(platform_core.get_ai_draft(self.user_id, "employer"))

    def test_draft_can_be_deleted(self):
        platform_core.save_ai_draft(self.user_id, "candidate", {"city": "Саранск"})
        platform_core.delete_ai_draft(self.user_id)
        self.assertIsNone(platform_core.get_ai_draft(self.user_id, "candidate"))

    def test_invalid_role_is_rejected(self):
        with self.assertRaises(ValueError):
            platform_core.save_ai_draft(self.user_id, "admin", {"x": "y"})


if __name__ == "__main__":
    unittest.main()
