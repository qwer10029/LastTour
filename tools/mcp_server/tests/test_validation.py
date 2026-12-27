import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from lasttour_mcp.validation import validate_project_data


class ValidationTests(unittest.TestCase):
    def test_integrity_reports_each_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            self.assertFalse(validate_project_data(project).passed)
            data = project / "data"
            (data / "dialogues").mkdir(parents=True)
            (data / "invalid.json").write_text("{")
            (data / "dialogues/test.json").write_text('{"start_node":"a","nodes":{}}')
            (data / "ok.json").write_text('{"example":true}')
            result = validate_project_data(project)
            self.assertFalse(result.passed)
            self.assertEqual(result.files_checked, 3)
            self.assertEqual([issue.path for issue in result.issues],
                             ["data/dialogues/test.json", "data/invalid.json"])

    def test_validator_can_be_replaced(self):
        validator = Mock()
        self.assertIs(validate_project_data(Path("game"), validator), validator.return_value)
        validator.assert_called_once_with(Path("game"))
