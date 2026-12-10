"""Окно выбора файла, проверки и сохранения результата."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText


@dataclass(frozen=True)
class Result:
    report: str
    data: bytes | None = None
    suffix: str = ""


@dataclass(frozen=True)
class Setting:
    label: str
    default: str = ""
    choices: tuple[str, ...] = ()


def write_new_file(path: Path, data: bytes) -> None:
    stream = path.open("xb")
    try:
        with stream:
            stream.write(data)
    except OSError:
        path.unlink(missing_ok=True)
        raise


class Window:
    def __init__(
        self, root: tk.Tk, title: str, file_types: list[tuple[str, str]],
        run: Callable[..., Result], settings: tuple[Setting, ...] = (),
        action: str = "Проверить",
    ):
        self.root, self.file_types, self.run = root, file_types, run
        self.source: Path | None = None
        self.result: Result | None = None
        self.running = False
        self.events: Queue[Result | Exception] = Queue()
        self.fields: list[ttk.Entry | ttk.Combobox] = []
        root.title(title)
        root.geometry("795x495")
        root.minsize(545, 360)

        main = ttk.Frame(root, padding=15)
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(3, weight=1)
        bar = ttk.Frame(main)
        bar.grid(row=0, column=0, sticky="ew")
        self.choose_button = ttk.Button(bar, text="Выбрать файл…", command=self.choose)
        self.choose_button.pack(side="left")
        self.run_button = ttk.Button(bar, text=action, command=self.start, state="disabled")
        self.run_button.pack(side="left", padx=8)
        self.save_button = ttk.Button(bar, text="Сохранить копию…", command=self.save, state="disabled")
        self.save_button.pack(side="right")

        self.filename = tk.StringVar(value="Файл не выбран")
        ttk.Label(main, textvariable=self.filename, wraplength=500).grid(row=1, column=0, sticky="w", pady=9)
        if settings:
            panel = ttk.Frame(main)
            panel.grid(row=2, column=0, sticky="ew", pady=(0, 8))
            panel.columnconfigure(1, weight=1)
            for row, setting in enumerate(settings):
                ttk.Label(panel, text=setting.label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
                if setting.choices:
                    field = ttk.Combobox(panel, values=setting.choices, state="readonly")
                    field.set(setting.default or setting.choices[0])
                else:
                    field = ttk.Entry(panel)
                    field.insert(0, setting.default)
                field.grid(row=row, column=1, sticky="ew", pady=2)
                self.fields.append(field)

        self.output = ScrolledText(main, wrap="word", state="disabled", padx=8, pady=8, font="TkDefaultFont")
        self.output.grid(row=3, column=0, sticky="nsew")
        self.status = tk.StringVar(value="Выбери файл, чтобы начать.")
        ttk.Label(main, textvariable=self.status, wraplength=500).grid(row=4, column=0, sticky="w", pady=(8, 0))

    def show(self, text: str) -> None:
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")

    def choose(self) -> None:
        name = filedialog.askopenfilename(parent=self.root, filetypes=self.file_types)
        if name:
            self.source, self.result = Path(name), None
            self.filename.set(str(self.source))
            self.run_button.configure(state="normal")
            self.save_button.configure(state="disabled")
            self.show("")
            self.status.set("Файл выбран.")

    def start(self) -> None:
        if self.source is None or self.running:
            return
        self.running, self.result = True, None
        for button in (self.choose_button, self.run_button, self.save_button):
            button.configure(state="disabled")
        for field in self.fields:
            field.state(["disabled"])
        self.show("")
        self.status.set("Обрабатываю файл…")
        args = (self.source, *(field.get() for field in self.fields))
        Thread(target=self.worker, args=args, daemon=True).start()
        self.root.after(45, self.poll)

    def worker(self, *args) -> None:
        try:
            self.events.put(self.run(*args))
        except Exception as error:
            self.events.put(error)

    def poll(self) -> None:
        try:
            value = self.events.get_nowait()
        except Empty:
            self.root.after(45, self.poll)
            return
        self.running = False
        self.choose_button.configure(state="normal")
        self.run_button.configure(state="normal")
        for field in self.fields:
            field.state(["!disabled"])
        if isinstance(value, Exception):
            self.show(str(value) or type(value).__name__)
            self.status.set("Обработать файл не удалось.")
            return
        self.result = value
        self.show(value.report)
        self.status.set("Готово." if value.data is None else "Результат готов к сохранению.")
        if value.data is not None:
            self.save_button.configure(state="normal")

    def save(self) -> None:
        if self.source is None or self.result is None or self.result.data is None:
            return
        suffix = self.result.suffix
        name = filedialog.asksaveasfilename(
            parent=self.root, defaultextension=suffix, initialdir=str(self.source.parent),
            initialfile=f"{self.source.stem}-new{suffix}", filetypes=[(suffix[1:].upper(), f"*{suffix}")],
            confirmoverwrite=False,
        )
        if not name:
            return
        destination = Path(name)
        if destination.suffix.lower() != suffix:
            messagebox.showerror("Сохранение", f"Укажи расширение {suffix}.", parent=self.root)
            return
        try:
            write_new_file(destination, self.result.data)
        except FileExistsError:
            messagebox.showerror("Сохранение", "Файл уже существует. Выбери другое имя.", parent=self.root)
        except OSError as error:
            messagebox.showerror("Сохранение", str(error), parent=self.root)
        else:
            self.status.set(f"Сохранено · {destination.name}")


def launch(build: Callable[[tk.Tk], Window]) -> None:
    root = tk.Tk()
    build(root)
    root.mainloop()
