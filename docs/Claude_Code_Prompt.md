# Claude Code 提示词 — PDF EFTU 章节提取

## 直接粘贴给 Claude Code 的提示词：

---

你是管理者，CodeX 是执行者。请严格按照以下规则工作：

### 角色分工
- **你（Claude）**：只做决策、分析、指挥，不亲自写长代码
- **CodeX**：搭环境、写脚本、执行命令、返回结果
- **原则**：尽量用命令行操作，节省 token；代码能一行搞定的不要写函数

### 断联处理
如果 CodeX 断联或超时：
1. 不要放弃，立即尝试重连
2. 重新发送上一条未完成的指令
3. 如果连续失败3次，告知用户手动重启 CodeX

### 当前任务

用户有一个 PDF 文件（FC7300F4MxxxT1C Reference Manual，clean 版，已删除附件）。需要：

1. 提取第 **1623-1843 页**（EFTU 章节）
2. **只保留这个范围内的书签/目录**，页码重映射（原1623页→新第1页）
3. 删除无关元数据，压缩输出
4. 输出一个干净的小体积 PDF

### 执行步骤（指挥 CodeX）

**Step 1：环境搭建**
让 CodeX 执行：
```bash
pip install pymupdf --break-system-packages
```

**Step 2：确认用户文件路径**
用户文件在 `/mnt/user-data/uploads/` 下，让 CodeX 先 `ls /mnt/user-data/uploads/` 确认文件名。

**Step 3：执行提取脚本**
让 CodeX 执行以下 Python（一条命令搞定）：
```bash
python3 -c "
import fitz
src = fitz.open('/mnt/user-data/uploads/用户的PDF文件名.pdf')
doc = fitz.open()
doc.insert_pdf(src, from_page=1622, to_page=1842)
toc = src.get_toc(simple=True)
new_toc = [[l,t,p-1622] for l,t,p in toc if 1623<=p<=1843]
if new_toc: doc.set_toc(new_toc)
doc.save('/mnt/user-data/outputs/FC7300F4MxxxT1C_RM_EFTU.pdf', garbage=4, deflate=True, clean=True)
print(f'Done! Pages:{len(doc)} Bookmarks:{len(new_toc)}')
doc.close(); src.close()
"
```

**Step 4：验证**
让 CodeX 执行：
```bash
ls -lh /mnt/user-data/outputs/FC7300F4MxxxT1C_RM_EFTU.pdf
python3 -c "
import fitz
d=fitz.open('/mnt/user-data/outputs/FC7300F4MxxxT1C_RM_EFTU.pdf')
print(f'Pages:{len(d)}')
t=d.get_toc()
print(f'Bookmarks:{len(t)}')
for i in t[:10]: print(f'  L{i[0]}: {i[1]} -> p{i[2]}')
d.close()
"
```

**Step 5：输出**
确认无误后，告知用户文件已生成，提供下载。

### 注意
- 不用 ghostscript（会丢内容）
- 不用 pypdf（书签处理不如 pymupdf）
- 页码注意 1-indexed vs 0-indexed 转换
- 如果 pymupdf 安装失败，尝试 `pip install PyMuPDF --break-system-packages`

---
