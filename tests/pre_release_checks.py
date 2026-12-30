#!/usr/bin/env python3
"""Pre-release regression checks for the TABLO24 Mini App."""
from html.parser import HTMLParser
from pathlib import Path
import re
import json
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

    def test_caption_composition_keeps_manual_price_and_generates_useful_tags(self):
        match = re.search(
            r"  function composeCaption\(\) \{[\s\S]*?\n  \}\n\n  function updatePreview",
            HTML,
        )
        self.assertIsNotNone(match, "Could not isolate composeCaption() for behavior tests")
        function_source = match.group(0).split("\n\n  function updatePreview", 1)[0]
        scenarios = [
            {
                "name": "venus_shoe",
                "text": "کفش ونس سفید\nنوع کالا: کفش\nرنگ: سفید\nجنس: چرم مصنوعی\nتوضیحات:\nکاملاً سالم و تمیز",
                "price": "۱٬۲۰۰٬۰۰۰",
                "group": "پوشاک و مد",
                "subgroup": "کفش زنانه",
                "expected_order": ["نوع کالا: کفش", "قیمت (تومان): ۱٬۲۰۰٬۰۰۰", "رنگ: سفید"],
                "expected_tags": ["#پوشاک_و_مد", "#کفش_زنانه", "#کفش", "#ونس"],
            },
            {
                "name": "moulinex_air_fryer",
                "text": "عنوان: سرخ کن مولینکس\nنوع کالا: سرخ‌کن\nوضعیت: در حد نو\nسرخ کن مولینکس",
                "price": "2.500.000",
                "group": "خانه و آشپزخانه",
                "subgroup": "لوازم برقی آشپزخانه",
                "expected_order": ["عنوان: سرخ کن مولینکس", "نوع کالا: سرخ‌کن", "وضعیت: در حد نو", "قیمت (تومان): 2.500.000", "توضیحات:\nسرخ کن مولینکس"],
                "expected_tags": ["#خانه_و_آشپزخانه", "#لوازم_برقی_آشپزخانه", "#سرخ_کن", "#مولینکس"],
                "expected_description": "سرخ کن مولینکس",
            },
            {
                "name": "inline_description",
                "text": "عنوان: سرخ کن مولینکس\nنوع کالا: سرخ‌کن\nوضعیت: در حد نو\nتوضیحات: ظرفیت مناسب برای خانواده",
                "price": "2.500.000",
                "group": "خانه و آشپزخانه",
                "subgroup": "لوازم برقی آشپزخانه",
                "expected_order": ["عنوان: سرخ کن مولینکس", "نوع کالا: سرخ‌کن", "وضعیت: در حد نو", "قیمت (تومان): 2.500.000", "توضیحات:\nظرفیت مناسب برای خانواده"],
                "expected_tags": ["#خانه_و_آشپزخانه", "#لوازم_برقی_آشپزخانه", "#سرخ_کن", "#مولینکس"],
                "expected_description": "ظرفیت مناسب برای خانواده",
            },
            {
                "name": "moulinex_type_without_colon",
                "text": "عنوان: سرخ کن مولینکس\nوضعیت: در حد نو\nنوع کالا سرخ‌کن\nتوضیحات:\nسرخ کن مولینکس",
                "price": "2.500.000",
                "group": "خانه و آشپزخانه",
                "subgroup": "لوازم برقی آشپزخانه",
                "expected_order": ["عنوان: سرخ کن مولینکس", "نوع کالا: سرخ‌کن", "وضعیت: در حد نو", "قیمت (تومان): 2.500.000", "توضیحات:\nسرخ کن مولینکس"],
                "expected_tags": ["#خانه_و_آشپزخانه", "#لوازم_برقی_آشپزخانه", "#سرخ_کن", "#مولینکس"],
                "expected_description": "سرخ کن مولینکس",
            },
            {
                "name": "ordinary_listing",
                "text": "عنوان: سرخ کن مولینکس\nنوع کالا: لوازم برقی آشپزخانه\nوضعیت: سالم\nتوضیحات:\nکم کارکرد و تمیز",
                "price": "۵٬۵۰۰٬۰۰۰",
                "group": "خانه و آشپزخانه",
                "subgroup": "لوازم برقی آشپزخانه",
                "expected_order": ["عنوان: سرخ کن مولینکس", "نوع کالا: لوازم برقی آشپزخانه", "وضعیت: سالم", "قیمت (تومان): ۵٬۵۰۰٬۰۰۰", "توضیحات:"],
                "expected_tags": ["#خانه_و_آشپزخانه", "#لوازم_برقی_آشپزخانه", "#مولینکس"],
            },
        ]
        for scenario in scenarios:
            with self.subTest(scenario=scenario["name"]):
                payload = json.dumps(scenario, ensure_ascii=False)
                harness = (
                    "const data = " + payload + ";\n"
                    "const elements = {price:{value:data.price}, "
                    "adGroup:{selectedOptions:[{textContent:data.group}]}, "
                    "adSubgroup:{selectedOptions:[{textContent:data.subgroup}]}};\n"
                    "const $ = id => elements[id];\n"
                    "const editedText = {value:data.text}; const caption = {value:''};\n"
                    "const filterOcrBoilerplate = value => value;\n"
                    + function_source + "\n"
                    "composeCaption(); process.stdout.write(caption.value);"
                )
                result = subprocess.run(
                    ["node", "-e", harness],
                    capture_output=True, text=True, check=False
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                output = result.stdout
                for fragment in scenario["expected_order"]:
                    self.assertIn(fragment, output)
                positions = [output.index(fragment) for fragment in scenario["expected_order"]]
                self.assertEqual(positions, sorted(positions), output)
                for tag in scenario["expected_tags"]:
                    self.assertIn(tag, output)
                self.assertEqual(output.count("قیمت (تومان):"), 1, output)
                hashtags = [line for line in output.splitlines() if line.startswith("#")]
                self.assertEqual(len(hashtags), len(set(hashtags)), output)
                self.assertEqual(output.count("عنوان: کفش ونس سفید"), 1 if scenario["name"] == "venus_shoe" else 0, output)
                self.assertIn("توضیحات:\n", output)
                expected_description = scenario.get("expected_description") or ("کاملاً سالم و تمیز" if scenario["name"] == "venus_shoe" else "کم کارکرد و تمیز")
                self.assertIn(expected_description, output)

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
