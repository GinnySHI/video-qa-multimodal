from docx import Document

doc = Document(r'E:\grade4second\毕设\论文_最终版_v2.docx')
in_ch3 = False
ch3_text = []
for i, para in enumerate(doc.paragraphs):
    text = para.text.strip()
    if not text:
        continue
    if '第三章' in text and len(text) > 3:
        in_ch3 = True
    if in_ch3 and '第四章' in text and len(text) > 3 and i > 5:
        break
    if in_ch3:
        ch3_text.append((para.style.name, text))

print(f'第三章共 {len(ch3_text)} 个段落')
print('='*60)
for style, t in ch3_text:
    print(f'[{style}] {t[:80]}')
