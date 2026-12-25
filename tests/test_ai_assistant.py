import os
import unittest
from unittest.mock import patch

from ai_assistant import ask_assistant, AssistantUnavailable


class AssistantTests(unittest.TestCase):
    def test_requires_api_key(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            with self.assertRaises(AssistantUnavailable):
                ask_assistant("Помоги составить резюме")

    def test_rejects_empty_question(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False):
            with self.assertRaises(ValueError):
                ask_assistant(" ")

    def test_rejects_oversized_question(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False):
            with self.assertRaises(ValueError):
                ask_assistant("x" * 3001)


if __name__ == "__main__":
    unittest.main()
