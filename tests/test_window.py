from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
import time
import tkinter as tk
import unittest
from unittest.mock import patch
from zipfile import ZipFile


class WindowTest(unittest.TestCase):
    def test_choose_and_process_input(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        build = run_path(str(Path(__file__).resolve().parents[1] / "SlideFonts.pyw"))["build"]
        window = build(root)
        with TemporaryDirectory() as directory:
            parent = Path(directory)
            source = parent / "example.pptx"
            with ZipFile(source, "w") as archive:
                archive.writestr("ppt/presentation.xml", "<presentation/>")
                archive.writestr("ppt/slides/slide1.xml", '<slide><latin typeface="Demo Font 4086"/></slide>')
            with patch("file_window.filedialog.askopenfilename", return_value=str(source)):
                window.choose_button.invoke()
            values = ()
            for field, value in zip(window.fields, values):
                field.insert(0, value)
            window.run_button.invoke()
            deadline = time.monotonic() + 5
            while window.running and time.monotonic() < deadline:
                root.update()
                time.sleep(0.01)
            self.assertFalse(window.running)
            self.assertIsNotNone(window.result, window.output.get("1.0", "end"))
            self.assertIn('Не найден · Demo Font 4086', window.result.report)
