"""Сверяет семейства шрифтов в PPTX со списком текущего компьютера."""

from collections import defaultdict
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile


PART = re.compile(r"ppt/(slides/slide\d+|slideMasters/slideMaster\d+|slideLayouts/slideLayout\d+|theme/theme\d+)\.xml")
FACE_TAGS = {"latin", "ea", "cs", "sym"}
MAX_XML = 3 * 1024 * 1024
MAX_TOTAL_XML = 28 * 1024 * 1024


class Container:
    def __init__(self, stream, size: int):
        self.stream, self.size = stream, size
        self.seek, self.tell, self.seekable = stream.seek, stream.tell, stream.seekable

    def read(self, size: int = -1) -> bytes:
        if size < 0:
            size = self.size - self.tell()
        if size > 4 * 1024 * 1024:
            raise ValueError("Таблица частей PPTX больше 4 МиБ.")
        return self.stream.read(size)


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def read_xml(archive: ZipFile, part: str) -> ET.Element:
    info = archive.getinfo(part)
    if info.compress_type not in {ZIP_STORED, ZIP_DEFLATED} or info.flag_bits & 1:
        raise ValueError(f"Не удалось прочитать способ хранения части {part}.")
    with archive.open(part) as member:
        data = member.read(MAX_XML + 1)
    if len(data) > MAX_XML:
        raise ValueError(f"Часть {part} больше 3 МиБ.")
    if b"<!DOCTYPE" in data.replace(b"\0", b""):
        raise ValueError(f"Недопустимое объявление XML в {part}.")
    try:
        return ET.fromstring(data)
    except ET.ParseError as error:
        raise ValueError(f"Не удалось прочитать XML в {part}.") from error


def parts_in_presentation(path: Path) -> tuple[dict[str, tuple[str, ...]], set[str]]:
    size = path.stat().st_size
    if size > 128 * 1024 * 1024:
        raise ValueError("Презентация больше 128 МиБ.")
    found: dict[str, set[str]] = defaultdict(set)
    embedded = set()
    try:
        with path.open("rb") as stream, ZipFile(Container(stream, size)) as archive:
            if len(archive.infolist()) > 10_000:
                raise ValueError("В презентации больше 10 000 частей.")
            names = {entry.filename for entry in archive.infolist()}
            if "ppt/presentation.xml" not in names:
                raise ValueError("В контейнере не найдена презентация PowerPoint.")
            presentation = read_xml(archive, "ppt/presentation.xml")
            for entry in presentation.iter():
                if local_name(entry.tag) == "embeddedFont":
                    for font in entry:
                        if local_name(font.tag) == "font" and (face := font.get("typeface", "").strip()):
                            embedded.add(face.casefold())

            parts = sorted(name for name in names if PART.fullmatch(name))
            if sum(archive.getinfo(part).file_size for part in parts) > MAX_TOTAL_XML:
                raise ValueError("XML с оформлением больше 28 МиБ.")
            theme_faces = set()
            slides_exist = False
            for part in parts:
                root = read_xml(archive, part)
                if part.startswith("ppt/theme/"):
                    for font in root.iter():
                        if local_name(font.tag) in {"majorFont", "minorFont"}:
                            for child in font:
                                if local_name(child.tag) in FACE_TAGS and (name := child.get("typeface", "").strip()):
                                    theme_faces.add((name, part))
                    continue
                slides_exist |= part.startswith("ppt/slides/")
                for node in root.iter():
                    if local_name(node.tag) not in FACE_TAGS:
                        continue
                    name = node.get("typeface", "").strip()
                    if name and not name.startswith(("+mj-", "+mn-")):
                        found[name].add(part)
            # Theme fonts can also be inherited by runs that have no typeface.
            if slides_exist:
                for name, part in theme_faces:
                    found[name].add(part)
    except (BadZipFile, EOFError, NotImplementedError, RuntimeError, UnicodeError) as error:
        raise ValueError(f"Не удалось прочитать контейнер PPTX. {error}") from error
    return {name: tuple(sorted(parts)) for name, parts in found.items()}, embedded


def font_report(path: Path, installed: tuple[str, ...], only_missing: bool = False) -> str:
    sources, embedded = parts_in_presentation(path)
    if not sources:
        return "Имена шрифтов в слайдах и оформлении не найдены."
    available = {name.lstrip("@").casefold() for name in installed}
    missing = 0
    rows = []
    for name, parts in sorted(sources.items(), key=lambda pair: pair[0].casefold()):
        key = name.lstrip("@").casefold()
        if key in available:
            status = "Установлен"
        elif key in embedded:
            status = "Встроен в презентацию"
        else:
            status = "Не найден"
            missing += 1
        if only_missing and status != "Не найден":
            continue
        locations = ", ".join(part.removeprefix("ppt/") for part in parts[:4])
        if len(parts) > 4:
            locations += f" и ещё {len(parts) - 4}"
        rows.append(f"{status} · {name}\n    {locations}")
    return f"Семейств {len(sources)} · Не найдено {missing}\n\n" + "\n".join(rows)
