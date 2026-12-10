from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from fonts import font_report


class SlideFontsTest(unittest.TestCase):
    def test_reports_installed_missing_theme_and_embedded_fonts(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "show.pptx"
            with ZipFile(path, "w") as archive:
                archive.writestr("ppt/presentation.xml", """
                    <presentation><embeddedFontLst><embeddedFont>
                      <font typeface="Packed"/>
                    </embeddedFont></embeddedFontLst></presentation>
                """)
                archive.writestr("ppt/slides/slide1.xml", """
                    <sld><latin typeface="Arial"/><latin typeface="Packed"/>
                    <latin typeface="Custom"/><latin typeface="+mj-lt"/></sld>
                """)
                archive.writestr("ppt/theme/theme1.xml", """
                    <theme><majorFont><latin typeface="Theme Head"/></majorFont></theme>
                """)
            report = font_report(path, ("arial",))
            missing_only = font_report(path, ("arial",), only_missing=True)
        self.assertIn("Установлен · Arial", report)
        self.assertIn("Встроен в презентацию · Packed", report)
        self.assertIn("Не найден · Custom", report)
        self.assertIn("Не найден · Theme Head", report)
        self.assertNotIn("+mj-lt", report)
        self.assertIn("Семейств 4 · Не найдено 2", missing_only)
        self.assertIn("Не найден · Custom", missing_only)
        self.assertNotIn("Установлен · Arial", missing_only)
        self.assertNotIn("Встроен в презентацию · Packed", missing_only)

    def test_rejects_bad_xml_and_non_presentation_archives(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "broken.pptx"
            with ZipFile(path, "w") as archive:
                archive.writestr("irrelevant.xml", "<root/>")
            with self.assertRaisesRegex(ValueError, "не найдена презентация"):
                font_report(path, ())
            with ZipFile(path, "w") as archive:
                archive.writestr("ppt/presentation.xml", "<broken")
            with self.assertRaisesRegex(ValueError, "XML"):
                font_report(path, ())


if __name__ == "__main__":
    unittest.main()
