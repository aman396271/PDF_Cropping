# PDF EFTU 章节提取任务指令

## 任务目标

从 FC7300F4MxxxT1C Reference Manual 的 clean 版本（已删除附件）中，提取第 1623-1843 页（EFTU 章节），生成一个独立的 PDF 文件，要求：

1. **只包含 1623-1843 页的内容**
2. **只保留该页面范围内的书签/目录索引**，并将页码重新映射到新文件（原第1623页 → 新第1页）
3. **删除所有无关的全局元数据**（StructTreeRoot、Names 等）
4. **输出文件尽量小**，压缩流数据

## 工作流程

### 第一步：搭建环境（命令行操作）

```bash
pip install pymupdf --break-system-packages
```

> 只用 pymupdf（即 fitz），不装多余的库。

### 第二步：执行 Python 脚本

使用 pymupdf 完成以下操作：

```python
import fitz  # pymupdf

# === 配置 ===
INPUT_PDF = "input.pdf"        # 用户提供的 clean 版 PDF 路径
OUTPUT_PDF = "output_EFTU.pdf" # 输出文件路径
START_PAGE = 1622              # 0-indexed，对应第1623页
END_PAGE = 1842                # 0-indexed，对应第1843页（含）

# === 1. 打开源文件并提取页面 ===
src = fitz.open(INPUT_PDF)
doc = fitz.open()  # 空文档

doc.insert_pdf(src, from_page=START_PAGE, to_page=END_PAGE)

# === 2. 提取并过滤书签（目录） ===
toc = src.get_toc(simple=True)  # [[level, title, page], ...]

new_toc = []
for level, title, page in toc:
    if START_PAGE + 1 <= page <= END_PAGE + 1:
        # 重映射页码：原页码 -> 新页码
        new_page = page - START_PAGE
        new_toc.append([level, title, new_page])

# === 3. 设置新文档的书签 ===
if new_toc:
    doc.set_toc(new_toc)

# === 4. 保存，启用压缩 ===
doc.save(OUTPUT_PDF, garbage=4, deflate=True, clean=True)

doc.close()
src.close()

print(f"完成！输出: {OUTPUT_PDF}")
print(f"页数: {END_PAGE - START_PAGE + 1}")
print(f"书签数: {len(new_toc)}")
```

### 关键参数说明

| 参数 | 说明 |
|------|------|
| `garbage=4` | 最高级别垃圾回收，删除所有未引用对象 |
| `deflate=True` | 压缩流数据 |
| `clean=True` | 清理页面内容流 |
| `from_page / to_page` | 0-indexed 页码范围 |
| `get_toc(simple=True)` | 获取 `[层级, 标题, 页码]` 格式的目录 |

### 第三步：验证输出

```bash
# 查看文件大小
ls -lh output_EFTU.pdf

# 用 Python 快速验证
python3 -c "
import fitz
doc = fitz.open('output_EFTU.pdf')
print(f'页数: {len(doc)}')
toc = doc.get_toc()
print(f'书签数: {len(toc)}')
for item in toc[:10]:
    print(f'  L{item[0]}: {item[1]} -> p{item[2]}')
doc.close()
"
```

## 注意事项

- **不要使用 ghostscript**，它会丢失此 PDF 的内容
- **不要使用 pypdf**，pymupdf 对书签处理更可靠
- 页码是 **1-indexed**（用户视角）vs **0-indexed**（pymupdf API），注意转换
- 如果书签层级有问题（子级出现在父级之前），需要修正层级关系

## 文件路径

用户的文件位于 Windows 路径，CodeX 环境中需要用户上传文件或挂载路径。脚本中的 `INPUT_PDF` 和 `OUTPUT_PDF` 需根据实际环境调整。
