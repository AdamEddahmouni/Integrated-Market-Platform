from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.check_public_presentation import validate_markdown


class PublicPresentationTests(unittest.TestCase):
    def test_local_images_and_heading_fragments_are_checked(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            readme = root / "README.md"
            (root / "guide.md").write_text("# Quick start\n", encoding="utf-8")
            readme.write_text(
                "# Welcome\n\n[Guide](guide.md#quick-start)\n"
                "[Top](#welcome)\n[Old](guide.md#old)\n"
                "![Screenshot](missing.png)\n"
                "[GitHub](https://github.com/example/repo)\n"
                "```text\n[Fixture](omitted.txt)\n```\n",
                encoding="utf-8",
            )
            errors = validate_markdown(root, readme)
            self.assertEqual(len(errors), 2)
            self.assertIn("guide.md#old", errors[0])
            self.assertIn("missing.png", errors[1])


if __name__ == "__main__":
    unittest.main()
