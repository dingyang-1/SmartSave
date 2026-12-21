from __future__ import annotations

import tkinter as tk
import uuid
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from ..db import Database
from ..models import GrantKind, SaveRequest
from ..services import Services


class SmartSaveApp:
    def __init__(self, database: Database) -> None:
        self.db = database
        self.services = Services(database)
        self.root = tk.Tk()
        self.root.title("Smart Save")
        self.root.geometry("900x650")
        self.filename = tk.StringVar(value="新建文件.txt")
        self.content = tk.StringVar(value="")
        self.folder = tk.StringVar()
        self.status = tk.StringVar(value="选择一个受管理文件夹后开始保存")
        self.preselect = tk.BooleanVar(value=False)
        self._build()
        self._refresh()

    def _build(self) -> None:
        main = ttk.Frame(self.root, padding=16)
        main.pack(fill="both", expand=True)
        ttk.Label(main, text="Smart Save", font=("Segoe UI", 20, "bold")).pack(anchor="w")
        ttk.Label(main, text="本地文件保存位置推荐 · 不上传文件内容").pack(anchor="w", pady=(0, 14))
        form = ttk.LabelFrame(main, text="保存文件", padding=12)
        form.pack(fill="x")
        ttk.Label(form, text="文件名").grid(row=0, column=0, sticky="w")
        name = ttk.Entry(form, textvariable=self.filename, width=58)
        name.grid(row=0, column=1, sticky="ew", padx=8)
        name.bind("<KeyRelease>", lambda _event: self._suggest())
        ttk.Label(form, text="保存到").grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.folder_box = ttk.Combobox(form, textvariable=self.folder, state="readonly", width=55)
        self.folder_box.grid(row=1, column=1, sticky="ew", padx=8, pady=(10, 0))
        self.folder_box.bind("<<ComboboxSelected>>", lambda _event: self._suggest())
        ttk.Checkbutton(form, text="允许高置信度预选（默认关闭）", variable=self.preselect, command=self._suggest).grid(row=2, column=1, sticky="w", pady=(10, 0))
        form.columnconfigure(1, weight=1)
        ttk.Label(main, text="文件内容（本地演示）").pack(anchor="w", pady=(14, 4))
        self.text = tk.Text(main, height=7, wrap="word")
        self.text.pack(fill="x")
        actions = ttk.Frame(main)
        actions.pack(fill="x", pady=12)
        ttk.Button(actions, text="选择管理目录", command=self._grant).pack(side="left")
        ttk.Button(actions, text="刷新索引", command=self._refresh).pack(side="left", padx=8)
        ttk.Button(actions, text="保存文件", command=self._save).pack(side="right")
        rec = ttk.LabelFrame(main, text="推荐位置", padding=10)
        rec.pack(fill="both", expand=True)
        self.recommendations = ttk.Treeview(rec, columns=("folder", "reason", "score"), show="headings", height=6)
        for column, title, width in (("folder", "位置", 300), ("reason", "理由", 360), ("score", "分数", 100)):
            self.recommendations.heading(column, text=title)
            self.recommendations.column(column, width=width)
        self.recommendations.pack(fill="both", expand=True)
        ttk.Label(main, textvariable=self.status).pack(anchor="w", pady=(10, 0))
        self.root.bind("<Control-s>", lambda _event: self._save())

    def _refresh(self) -> None:
        folders = self.db.folders()
        values = [f"{folder.id} | {folder.path}" for folder in folders]
        self._folder_ids = [folder.id for folder in folders]
        self.folder_box["values"] = values
        if values and not self.folder.get():
            self.folder.set(values[0])
        self._suggest()

    def _selected_folder(self) -> str | None:
        value = self.folder.get()
        return value.split(" | ", 1)[0] if " | " in value else None

    def _suggest(self) -> None:
        try:
            result = self.services.recommender.suggest(SaveRequest(uuid.uuid4().hex, self.filename.get(), self._selected_folder(), preselect_opt_in=self.preselect.get()))
        except (OSError, ValueError) as error:
            self.status.set(f"推荐不可用：{error}")
            return
        for item in self.recommendations.get_children():
            self.recommendations.delete(item)
        for recommendation in result.recommendations:
            folder = next((entry for entry in self.db.folders() if entry.id == recommendation.folder_id), None)
            if folder:
                self.recommendations.insert(
                    "", "end", values=(str(folder.path), recommendation.reason, f"{recommendation.score:.2f}")
                )
        self.status.set(f"{result.reason_code} · {result.latency_ms:.1f} ms")

    def _grant(self) -> None:
        path = filedialog.askdirectory(title="选择受管理的目录")
        if not path:
            return
        try:
            self.services.grant(Path(path), GrantKind.ROOT)
            self._refresh()
        except (OSError, ValueError) as error:
            messagebox.showerror("无法授权目录", str(error))

    def _save(self) -> None:
        folder_id = self._selected_folder()
        if not folder_id:
            messagebox.showwarning("还没有保存目录", "请先选择或授权一个目录。")
            return
        try:
            target = self.services.save_text(uuid.uuid4().hex, self.filename.get(), folder_id, self.text.get("1.0", "end-1c"))
            self.status.set(f"已保存：{target}")
        except FileExistsError:
            messagebox.showwarning("文件已存在", "目标位置已有同名文件，为保护原文件本次未覆盖。")
        except (OSError, ValueError) as error:
            messagebox.showerror("保存失败", str(error))

    def run(self) -> None:
        self.root.mainloop()
