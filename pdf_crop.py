from __future__ import annotations

import argparse
import sys
from pathlib import Path

import fitz


def parse_args() -> argparse.Namespace:
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(
        description="根据页码范围裁剪 PDF，并重建范围内书签。"
    )
    parser.add_argument("input_pdf", help="输入 PDF 文件路径")
    parser.add_argument("start_page", type=int, help="起始页码（从 1 开始）")
    parser.add_argument("end_page", type=int, help="结束页码（从 1 开始）")
    parser.add_argument(
        "output_pdf",
        nargs="?",
        help="输出 PDF 文件路径，省略时自动生成",
    )
    return parser.parse_args()


def default_output_path(input_path: Path, start_page: int, end_page: int) -> Path:
    """生成默认输出文件名。"""
    return input_path.with_name(
        f"{input_path.stem}_p{start_page}-{end_page}{input_path.suffix}"
    )


def validate_args(args: argparse.Namespace, page_count: int) -> tuple[Path, Path]:
    """校验参数并返回标准化后的路径。"""
    input_path = Path(args.input_pdf).expanduser().resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"输入文件不存在: {input_path}")
    if input_path.suffix.lower() != ".pdf":
        raise ValueError(f"输入文件不是 PDF: {input_path}")

    start_page = args.start_page
    end_page = args.end_page
    if start_page < 1 or end_page < 1:
        raise ValueError("起始页和结束页必须大于等于 1。")
    if start_page > end_page:
        raise ValueError("起始页不能大于结束页。")
    if end_page > page_count:
        raise ValueError(f"结束页超出范围，原 PDF 共 {page_count} 页。")

    output_path = (
        Path(args.output_pdf).expanduser().resolve()
        if args.output_pdf
        else default_output_path(input_path, start_page, end_page).resolve()
    )
    if output_path == input_path:
        raise ValueError("输出文件不能与输入文件相同。")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    return input_path, output_path


def normalize_toc_levels(toc_items: list[list[int | str]]) -> list[list[int | str]]:
    """修正书签层级：最小层级归一到 1，且不允许跳级。"""
    if not toc_items:
        return []

    min_level = min(int(item[0]) for item in toc_items)
    normalized: list[list[int | str]] = []
    previous_level = 1

    for index, item in enumerate(toc_items):
        level = int(item[0]) - min_level + 1
        if index == 0:
            level = 1
        else:
            level = max(1, level)
            if level > previous_level + 1:
                level = previous_level + 1

        normalized.append([level, item[1], int(item[2])])
        previous_level = level

    return normalized


def remap_toc(
    source_toc: list[list[int | str]], start_page: int, end_page: int
) -> list[list[int | str]]:
    """仅保留范围内书签，并将页码重映射到新文档。"""
    kept_items: list[list[int | str]] = []

    for item in source_toc:
        if len(item) < 3:
            continue

        level, title, page = item[0], item[1], item[2]
        if not isinstance(page, int):
            continue
        if start_page <= page <= end_page:
            kept_items.append([int(level), str(title), page - start_page + 1])

    return normalize_toc_levels(kept_items)


def remove_embedded_files(doc: fitz.Document) -> int:
    """删除文档级附件。"""
    if not hasattr(doc, "embfile_names"):
        return 0

    removed = 0
    for name in list(doc.embfile_names()):
        doc.embfile_del(name)
        removed += 1
    return removed


def remove_file_attachment_annots(doc: fitz.Document) -> int:
    """删除页面中的文件附件批注。"""
    removed = 0
    for page in doc:
        annots = list(page.annots(types=[fitz.PDF_ANNOT_FILE_ATTACHMENT]) or [])
        for annot in annots:
            page.delete_annot(annot)
            removed += 1
    return removed


def format_size(size_bytes: int) -> str:
    """将字节数格式化为更易读的字符串。"""
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(size_bytes)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.2f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{size_bytes} B"


def crop_pdf(
    input_path: Path,
    start_page: int,
    end_page: int,
    output_path: Path,
    drop_embedded_files: bool = True,
    drop_attachment_annots: bool = True,
) -> tuple[int, int, int]:
    """执行 PDF 裁剪、书签重建和附件清理。"""
    src_doc = fitz.open(input_path)
    out_doc = fitz.open()

    try:
        source_toc = src_doc.get_toc(simple=True)
        out_doc.insert_pdf(
            src_doc,
            from_page=start_page - 1,
            to_page=end_page - 1,
        )

        new_toc = remap_toc(source_toc, start_page, end_page)
        out_doc.set_toc(new_toc)

        if drop_embedded_files:
            remove_embedded_files(out_doc)
        if drop_attachment_annots:
            remove_file_attachment_annots(out_doc)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        out_doc.save(output_path, garbage=4, deflate=True, clean=True)
    finally:
        out_doc.close()
        src_doc.close()

    file_size = output_path.stat().st_size
    return end_page - start_page + 1, len(new_toc), file_size


def main() -> int:
    """脚本入口。"""
    try:
        args = parse_args()
        source_doc = fitz.open(args.input_pdf)
        try:
            input_path, output_path = validate_args(args, source_doc.page_count)
        finally:
            source_doc.close()

        page_count, toc_count, file_size = crop_pdf(
            input_path=input_path,
            start_page=args.start_page,
            end_page=args.end_page,
            output_path=output_path,
        )

        print("处理完成")
        print(f"输出文件: {output_path}")
        print(f"页数: {page_count}")
        print(f"书签数: {toc_count}")
        print(f"文件大小: {format_size(file_size)} ({file_size} bytes)")
        return 0
    except Exception as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
