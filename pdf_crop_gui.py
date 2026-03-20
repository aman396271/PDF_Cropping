from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import fitz

from pdf_crop import crop_pdf, default_output_path, format_size


class PDFCropGUI:
    """PDF 裁剪工具图形界面。"""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("PDF 裁剪工具")
        self.root.minsize(760, 360)

        self.input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.start_var = tk.StringVar(value="1")
        self.end_var = tk.StringVar(value="1")
        self.page_count_var = tk.StringVar(value="共 0 页")
        self.validation_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="状态：等待操作…")
        self.remove_embedded_var = tk.BooleanVar(value=True)
        self.remove_page_annot_var = tk.BooleanVar(value=True)

        self.page_count = 0
        self.processing = False
        self.output_auto = True
        self.last_auto_output = ""
        self.last_output_path: Path | None = None
        self._updating_output = False
        self.result_queue: queue.Queue[tuple[str, object]] = queue.Queue()

        self._build_ui()
        self._bind_events()
        self._refresh_validation()
        self.root.after(120, self._poll_result_queue)

    def _build_ui(self) -> None:
        """构建界面布局。"""
        default_font = ("Microsoft YaHei UI", 10)
        title_font = ("Microsoft YaHei UI", 13, "bold")

        self.root.option_add("*Font", default_font)

        main = ttk.Frame(self.root, padding=16)
        main.grid(sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main.columnconfigure(1, weight=1)

        title_label = ttk.Label(main, text="PDF 裁剪工具", font=title_font)
        title_label.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))

        ttk.Separator(main, orient="horizontal").grid(
            row=1, column=0, columnspan=3, sticky="ew", pady=(0, 12)
        )

        ttk.Label(main, text="输入文件:").grid(row=2, column=0, sticky="w", padx=(0, 8))
        self.input_entry = ttk.Entry(
            main, textvariable=self.input_var, state="readonly", width=78
        )
        self.input_entry.grid(row=2, column=1, sticky="ew", pady=4)
        self.input_browse_button = ttk.Button(
            main, text="浏览", command=self._browse_input_file, width=10
        )
        self.input_browse_button.grid(row=2, column=2, sticky="e", padx=(8, 0))

        ttk.Label(main, text="输出文件:").grid(row=3, column=0, sticky="w", padx=(0, 8))
        self.output_entry = ttk.Entry(main, textvariable=self.output_var, width=78)
        self.output_entry.grid(row=3, column=1, sticky="ew", pady=4)
        self.output_browse_button = ttk.Button(
            main, text="浏览", command=self._browse_output_file, width=10
        )
        self.output_browse_button.grid(row=3, column=2, sticky="e", padx=(8, 0))

        ttk.Separator(main, orient="horizontal").grid(
            row=4, column=0, columnspan=3, sticky="ew", pady=12
        )

        page_frame = ttk.Frame(main)
        page_frame.grid(row=5, column=0, columnspan=3, sticky="w")

        ttk.Label(page_frame, text="起始页:").grid(row=0, column=0, sticky="w")
        self.start_entry = ttk.Entry(page_frame, textvariable=self.start_var, width=10)
        self.start_entry.grid(row=0, column=1, sticky="w", padx=(6, 18))

        ttk.Label(page_frame, text="结束页:").grid(row=0, column=2, sticky="w")
        self.end_entry = ttk.Entry(page_frame, textvariable=self.end_var, width=10)
        self.end_entry.grid(row=0, column=3, sticky="w", padx=(6, 18))

        self.page_count_label = ttk.Label(page_frame, textvariable=self.page_count_var)
        self.page_count_label.grid(row=0, column=4, sticky="w")

        self.validation_label = ttk.Label(
            main, textvariable=self.validation_var, foreground="red"
        )
        self.validation_label.grid(
            row=6, column=0, columnspan=3, sticky="w", pady=(6, 0)
        )

        ttk.Separator(main, orient="horizontal").grid(
            row=7, column=0, columnspan=3, sticky="ew", pady=12
        )

        ttk.Label(main, text="附件处理:").grid(row=8, column=0, sticky="w")
        attachment_frame = ttk.Frame(main)
        attachment_frame.grid(row=9, column=0, columnspan=3, sticky="w", pady=(4, 0))

        self.embedded_check = ttk.Checkbutton(
            attachment_frame,
            text="删除嵌入附件",
            variable=self.remove_embedded_var,
        )
        self.embedded_check.grid(row=0, column=0, sticky="w", padx=(0, 20))

        self.page_annot_check = ttk.Checkbutton(
            attachment_frame,
            text="删除页面附件批注",
            variable=self.remove_page_annot_var,
        )
        self.page_annot_check.grid(row=0, column=1, sticky="w")

        ttk.Separator(main, orient="horizontal").grid(
            row=10, column=0, columnspan=3, sticky="ew", pady=12
        )

        button_frame = ttk.Frame(main)
        button_frame.grid(row=11, column=0, columnspan=3, pady=(2, 10))
        self.start_button = ttk.Button(
            button_frame, text="开始裁剪", command=self._start_crop, width=18
        )
        self.start_button.grid(row=0, column=0)

        status_frame = ttk.Frame(main)
        status_frame.grid(row=12, column=0, columnspan=3, sticky="ew")
        status_frame.columnconfigure(0, weight=1)

        self.status_label = ttk.Label(status_frame, textvariable=self.status_var)
        self.status_label.grid(row=0, column=0, sticky="w")

        self.open_folder_button = ttk.Button(
            status_frame,
            text="打开所在文件夹",
            command=self._open_output_folder,
            state="disabled",
            width=16,
        )
        self.open_folder_button.grid(row=0, column=1, sticky="e")

    def _bind_events(self) -> None:
        """绑定交互事件。"""
        self.start_var.trace_add("write", self._on_range_change)
        self.end_var.trace_add("write", self._on_range_change)
        self.output_var.trace_add("write", self._on_output_change)
        self.output_entry.bind("<KeyRelease>", self._mark_output_manual)

    def _browse_input_file(self) -> None:
        """选择输入 PDF 并读取页数。"""
        initial_dir = self._initial_input_dir()
        file_path = filedialog.askopenfilename(
            title="选择输入 PDF",
            initialdir=initial_dir,
            filetypes=[("PDF 文件", "*.pdf")],
        )
        if not file_path:
            return

        resolved_path = Path(file_path).expanduser().resolve()
        try:
            with fitz.open(resolved_path) as doc:
                self.page_count = doc.page_count
        except Exception as exc:
            messagebox.showerror("错误", f"无法读取 PDF 文件：\n{exc}")
            return

        self.input_var.set(str(resolved_path))
        self.page_count_var.set(f"共 {self.page_count} 页")
        self.start_var.set("1")
        self.end_var.set(str(self.page_count))
        self.output_auto = True
        self.last_output_path = None
        self.status_var.set("状态：等待操作…")
        self.open_folder_button.configure(state="disabled")
        self._update_default_output()
        self._refresh_validation()

    def _browse_output_file(self) -> None:
        """选择输出 PDF 路径。"""
        initial_dir = self._initial_output_dir()
        initial_file = self._initial_output_name()
        file_path = filedialog.asksaveasfilename(
            title="选择输出 PDF",
            initialdir=initial_dir,
            initialfile=initial_file,
            defaultextension=".pdf",
            filetypes=[("PDF 文件", "*.pdf")],
        )
        if not file_path:
            return

        self.output_auto = False
        self._set_output_value(str(Path(file_path).expanduser().resolve()))
        self._refresh_validation()

    def _initial_input_dir(self) -> str:
        """推断输入文件对话框初始目录。"""
        input_text = self.input_var.get().strip()
        if input_text:
            return str(Path(input_text).expanduser().resolve().parent)
        return str(Path.cwd())

    def _initial_output_dir(self) -> str:
        """推断输出文件对话框初始目录。"""
        output_text = self.output_var.get().strip()
        if output_text:
            try:
                return str(Path(output_text).expanduser().resolve().parent)
            except OSError:
                pass
        input_text = self.input_var.get().strip()
        if input_text:
            return str(Path(input_text).expanduser().resolve().parent)
        return str(Path.cwd())

    def _initial_output_name(self) -> str:
        """推断输出文件对话框默认文件名。"""
        output_text = self.output_var.get().strip()
        if output_text:
            return Path(output_text).name
        return "output.pdf"

    def _on_range_change(self, *_args: object) -> None:
        """页码变化时更新默认输出路径并重新校验。"""
        self._update_default_output()
        self._refresh_validation()

    def _on_output_change(self, *_args: object) -> None:
        """输出路径变化时重新校验。"""
        if self._updating_output:
            return
        self._refresh_validation()

    def _mark_output_manual(self, _event: tk.Event) -> None:
        """用户手动编辑输出路径后停止自动命名。"""
        if not self._updating_output:
            self.output_auto = False
        self._refresh_validation()

    def _set_output_value(self, value: str) -> None:
        """在不触发手动标记的情况下更新输出框。"""
        self._updating_output = True
        self.output_var.set(value)
        self._updating_output = False

    def _update_default_output(self) -> None:
        """根据输入文件与页码生成默认输出路径。"""
        if not self.output_auto:
            return

        input_text = self.input_var.get().strip()
        if not input_text:
            return

        start_page = self._parse_positive_int(self.start_var.get())
        end_page = self._parse_positive_int(self.end_var.get())
        if start_page is None or end_page is None:
            return

        output_path = default_output_path(
            Path(input_text).expanduser().resolve(),
            start_page,
            end_page,
        ).resolve()
        self.last_auto_output = str(output_path)
        self._set_output_value(self.last_auto_output)

    def _parse_positive_int(self, value: str) -> int | None:
        """将输入框文本解析为正整数。"""
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    def _validation_error(self) -> str:
        """返回当前界面的校验错误信息。"""
        input_text = self.input_var.get().strip()
        if not input_text:
            return "请选择输入 PDF 文件。"

        try:
            input_path = Path(input_text).expanduser().resolve()
        except OSError as exc:
            return f"输入文件路径无效：{exc}"
        if not input_path.exists():
            return "输入 PDF 文件不存在。"
        if input_path.suffix.lower() != ".pdf":
            return "输入文件必须是 PDF。"
        if self.page_count <= 0:
            return "无法读取当前 PDF 的页数。"

        start_page = self._parse_positive_int(self.start_var.get())
        end_page = self._parse_positive_int(self.end_var.get())
        if start_page is None or end_page is None:
            return "起始页和结束页必须为整数。"
        if start_page < 1 or end_page < 1:
            return "页码必须大于等于 1。"
        if start_page > end_page:
            return "起始页不能大于结束页。"
        if end_page > self.page_count:
            return f"页码超出范围，当前文件共 {self.page_count} 页。"

        output_text = self.output_var.get().strip()
        if not output_text:
            return "请设置输出文件路径。"

        try:
            output_path = Path(output_text).expanduser().resolve()
        except OSError as exc:
            return f"输出文件路径无效：{exc}"
        if output_path.suffix.lower() != ".pdf":
            return "输出文件必须是 PDF。"
        if output_path == input_path:
            return "输出文件不能与输入文件相同。"

        return ""

    def _refresh_validation(self) -> None:
        """更新提示信息和按钮状态。"""
        error = self._validation_error()
        self.validation_var.set(error)
        self.start_button.configure(
            state="disabled" if self.processing or error else "normal"
        )

    def _start_crop(self) -> None:
        """启动后台裁剪线程。"""
        self._refresh_validation()
        error = self.validation_var.get()
        if self.processing or error:
            if error:
                messagebox.showerror("参数错误", error)
            return

        input_path = Path(self.input_var.get()).expanduser().resolve()
        output_path = Path(self.output_var.get()).expanduser().resolve()
        start_page = int(self.start_var.get())
        end_page = int(self.end_var.get())
        drop_embedded_files = self.remove_embedded_var.get()
        drop_attachment_annots = self.remove_page_annot_var.get()

        self.processing = True
        self.last_output_path = None
        self.status_var.set("状态：正在处理…")
        self.start_button.configure(state="disabled")
        self.open_folder_button.configure(state="disabled")

        # PDF 处理放到后台线程，避免阻塞主线程。
        worker = threading.Thread(
            target=self._run_crop_worker,
            args=(
                input_path,
                start_page,
                end_page,
                output_path,
                drop_embedded_files,
                drop_attachment_annots,
            ),
            daemon=True,
        )
        worker.start()

    def _run_crop_worker(
        self,
        input_path: Path,
        start_page: int,
        end_page: int,
        output_path: Path,
        drop_embedded_files: bool,
        drop_attachment_annots: bool,
    ) -> None:
        """执行后台 PDF 处理。"""
        try:
            page_count, toc_count, file_size = crop_pdf(
                input_path=input_path,
                start_page=start_page,
                end_page=end_page,
                output_path=output_path,
                drop_embedded_files=drop_embedded_files,
                drop_attachment_annots=drop_attachment_annots,
            )
            self.result_queue.put(
                (
                    "success",
                    {
                        "page_count": page_count,
                        "toc_count": toc_count,
                        "file_size": file_size,
                        "output_path": str(output_path),
                    },
                )
            )
        except Exception as exc:
            self.result_queue.put(("error", str(exc)))

    def _poll_result_queue(self) -> None:
        """轮询后台线程结果，并安全更新 UI。"""
        try:
            while True:
                kind, payload = self.result_queue.get_nowait()
                if kind == "success":
                    data = payload if isinstance(payload, dict) else {}
                    self.processing = False
                    self.last_output_path = Path(str(data.get("output_path", "")))
                    self.status_var.set(
                        "状态：✓ 完成："
                        f"{data.get('page_count', 0)} 页，"
                        f"{data.get('toc_count', 0)} 个书签，"
                        f"{format_size(int(data.get('file_size', 0)))}"
                    )
                    self.open_folder_button.configure(state="normal")
                    self._refresh_validation()
                elif kind == "error":
                    self.processing = False
                    self.status_var.set("状态：处理失败")
                    self.open_folder_button.configure(state="disabled")
                    self._refresh_validation()
                    messagebox.showerror("处理失败", str(payload))
        except queue.Empty:
            pass
        finally:
            self.root.after(120, self._poll_result_queue)

    def _open_output_folder(self) -> None:
        """打开输出文件所在目录。"""
        if self.last_output_path is None:
            messagebox.showwarning("提示", "当前还没有可打开的输出目录。")
            return

        folder = self.last_output_path.parent
        if not folder.exists():
            messagebox.showerror("错误", "输出目录不存在。")
            return

        try:
            if sys.platform.startswith("win"):
                os.startfile(str(folder))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except Exception as exc:
            messagebox.showerror("错误", f"无法打开目录：\n{exc}")


def main() -> None:
    """程序入口。"""
    root = tk.Tk()
    PDFCropGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
