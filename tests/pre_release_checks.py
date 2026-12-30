#!/usr/bin/env python3
"""Pre-release regression checks for the TABLO24 Mini App."""
from html.parser import HTMLParser
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8")


class MarkupInspector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.inputs = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.append(attrs["id"])
        if tag == "input" and attrs.get("id"):
            self.inputs[attrs["id"]] = attrs


class MiniAppRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = MarkupInspector()
        cls.parser.feed(HTML)

    def test_no_duplicate_html_ids(self):
        ids = self.parser.ids
        duplicates = sorted({item for item in ids if ids.count(item) > 1})
        self.assertEqual(duplicates, [], f"Duplicate HTML id values: {duplicates}")

    def test_required_image_inputs_exist(self):
        for element_id in ("ocrImages", "mainImage"):
            self.assertIn(element_id, self.parser.inputs, f"Missing input #{element_id}")
            self.assertEqual(self.parser.inputs[element_id].get("type"), "file")
            self.assertTrue(self.parser.inputs[element_id].get("accept"), f"Missing accept on #{element_id}")
        self.assertIn("multiple", self.parser.inputs["ocrImages"])
        self.assertIn("image", self.parser.inputs["mainImage"]["accept"].lower())

    def test_image_selection_and_preview_handlers_exist(self):
        self.assertRegex(HTML, r"ocrInput\.addEventListener\(['\"]change['\"],\s*updateOcrFiles\)")
        self.assertRegex(HTML, r"mainInput\.addEventListener\(['\"]change['\"],")
        self.assertIn("URL.createObjectURL(file)", HTML)
        self.assertIn("liveImage.src = state.mainUrl", HTML)
        self.assertIn("liveImage.onload", HTML)
        self.assertIn("liveImage.onerror", HTML)

    def test_submission_keeps_image_validation(self):
        for expected in (
            "MAX_MAIN_IMAGE_BYTES",
            "image.size > MAX_MAIN_IMAGE_BYTES",
            "image_base64: imageBase64",
            "image_mime: image.type",
            "image_name:",
        ):
            self.assertIn(expected, HTML)
        for mime in ("image/jpeg", "image/png", "image/webp"):
            self.assertIn(mime, HTML)

    def test_all_inline_javascript_passes_node_syntax_check(self):
        scripts = re.findall(r"<script\b([^>]*)>([\s\S]*?)</script>", HTML, re.IGNORECASE)
        inline_scripts = [
            body for attrs, body in scripts
            if not re.search(r"\bsrc\s*=", attrs, re.IGNORECASE)
        ]
        self.assertTrue(inline_scripts, "No inline JavaScript found")
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as handle:
            handle.write("\n;\n".join(inline_scripts))
            temp_path = handle.name
        try:
            result = subprocess.run(
                ["node", "--check", temp_path],
                capture_output=True, text=True, check=False
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        finally:
            Path(temp_path).unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
