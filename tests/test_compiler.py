import json
import unittest
from company_brain import compile_skill_locally, build_skill_markdown, slugify

class CompilerTests(unittest.TestCase):
    def test_keeps_order_and_all_steps(self):
        notes = "\n".join(f"{i}. Step {i}" for i in range(1, 20)) + "\nAlways ask for approval."
        draft = compile_skill_locally("Test workflow", notes)
        self.assertIn("19. Step 19", draft["body"])
        self.assertIn("20. Always ask for approval.", draft["body"])
        self.assertIn("- Always ask for approval.", draft["body"])
        self.assertLess(draft["body"].index("1. Step 1"), draft["body"].index("19. Step 19"))
    def test_safe_frontmatter(self):
        skill = build_skill_markdown("A: name #!", "Note: \"test\"\n---", "body")
        lines = skill.splitlines()
        self.assertEqual(lines[1], "name: a-name")
        self.assertEqual(json.loads(lines[2].split(": ", 1)[1]), 'Note: "test" ---')
        self.assertEqual(lines[3], "---")
    def test_slug_bounds(self):
        self.assertEqual(slugify("../A//B"), "a-b")
        self.assertEqual(slugify("é"), "e")
        self.assertEqual(slugify("!!!"), "company-skill")
        self.assertLessEqual(len(slugify("a-"*100)), 64)
        self.assertFalse(slugify("a"*63+" b").endswith("-"))
    def test_empty(self):
        with self.assertRaises(ValueError):
            compile_skill_locally("Empty", " \n ")
    def test_unicode_and_short_steps(self):
        draft = compile_skill_locally("", "• Log\n✓ Check\n2. Go")
        self.assertIn("1. Log", draft["body"])
        self.assertIn("2. ✓ Check", draft["body"])
        self.assertIn("3. Go", draft["body"])
    def test_deterministic(self):
        args = ("Test", "1. Do this\n2. Do not do that.", "sop")
        self.assertEqual(compile_skill_locally(*args), compile_skill_locally(*args))

if __name__ == "__main__":
    unittest.main()
