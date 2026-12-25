import os
import tempfile
import unittest

TEMP_DIR = tempfile.TemporaryDirectory()
os.environ["PLATFORM_DB_PATH"] = os.path.join(TEMP_DIR.name, "test-platform.db")

import platform_core


class PlatformCoreTests(unittest.TestCase):
    def setUp(self):
        platform_core.init_platform_db()

    def test_schema_initializes_and_health_endpoint_works(self):
        app = __import__("flask").Flask(__name__)
        app.register_blueprint(platform_core.platform_bp)
        response = app.test_client().get("/platform/health")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])

    def test_only_active_vacancies_are_public(self):
        with platform_core.connect() as conn:
            conn.execute(
                "INSERT INTO vacancies (title, city, status) VALUES (?, ?, ?)",
                ("Водитель", "Саранск", "active"),
            )
            conn.execute(
                "INSERT INTO vacancies (title, city, status) VALUES (?, ?, ?)",
                ("Черновик", "Саранск", "draft"),
            )
        items = platform_core.list_active_vacancies("Саранск", 10)
        self.assertEqual([item["title"] for item in items], ["Водитель"])

    def test_limit_is_bounded(self):
        self.assertEqual(platform_core.list_active_vacancies(limit=500), [])


if __name__ == "__main__":
    unittest.main()
