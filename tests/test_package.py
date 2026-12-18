import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SkillPackageTests(unittest.TestCase):
    def test_skill_metadata_is_portable(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8-sig")
        self.assertTrue(text.startswith("---\n"))
        frontmatter = text[4:].split("\n---\n", 1)[0]
        name = re.search(r"^name:\s*(.+)$", frontmatter, re.MULTILINE).group(1).strip()
        description = re.search(r"^description:\s*(.+)$", frontmatter, re.MULTILINE).group(1).strip()
        self.assertEqual(name, "ai-shopping-assistant")
        self.assertRegex(name, r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
        self.assertLessEqual(len(description), 1024)
        self.assertTrue(description.startswith("Use when"))
        self.assertIn("Taobao", description)
        self.assertIn("compare prices", description)

    def test_disclosure_and_read_only_rules_are_present(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8-sig")
        self.assertIn("affiliate links", text)
        self.assertIn("does not guarantee the lowest price", text)
        self.assertIn("Never add to cart, place an order, pay", text)
        self.assertIn("APPSECRET", text)

    def test_eval_file_is_valid_json(self):
        data = json.loads((ROOT / "evals" / "evals.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(data["skill_name"], "ai-shopping-assistant")
        self.assertGreaterEqual(len(data["evals"]), 5)


if __name__ == "__main__":
    unittest.main()

