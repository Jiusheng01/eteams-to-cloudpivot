import re, pathlib, sys
root = pathlib.Path(r'D:\奥哲迁移\自动化\eteams-research\agents\05-platform\_work\js')
pat = re.compile(r'''["'](/api/[^"' ]{2,180})["']''')
urls = set()
for p in root.glob('*cusapp*.js'):
    text = p.read_text(encoding='utf-8', errors='ignore')
    for m in pat.finditer(text):
        u = m.group(1)
        if 'cusapp' in u or '/app/' in u:
            urls.add(u)
print(len(urls))
for u in sorted(urls):
    print(u)
