"""Точка запуска SlideFonts."""

from tkinter import font

from file_window import Result, Setting, Window, launch
from fonts import font_report


def build(root):
    installed = font.families(root)
    return Window(
        root, "SlideFonts · Шрифты презентации", [("Презентации PowerPoint", "*.pptx")],
        lambda path, scope: Result(font_report(path, installed, scope == "Только недостающие")),
        (Setting("Результаты", choices=("Все шрифты", "Только недостающие")),),
    )


if __name__ == "__main__":
    launch(build)
