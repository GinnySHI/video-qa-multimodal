# 验证文档结构 - 检查所有章节标题
from docx import Document
doc = Document(r'E:\grade4second\毕设\论文_最终版_v2.docx')
print(f"总段落数: {len(doc.paragraphs)}")
for i, p in enumerate(doc.paragraphs):
    t = p.text.strip()
    if t and ('第' in t and '章' in t or 'Heading' in p.style.name):
        print(f"  [{i:3d}] [{p.style.name}] {t[:60]}")
