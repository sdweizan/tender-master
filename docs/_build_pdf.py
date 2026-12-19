# -*- coding: utf-8 -*-
"""把招投标平台使用指南的 Markdown 转成 HTML（供 Chrome 无头打印 PDF）。"""
import pathlib
import markdown

root = pathlib.Path(__file__).resolve().parent
md_path = root / "招投标平台使用指南.md"
html_path = root / "_guide.html"

text = md_path.read_text(encoding="utf-8")

body = markdown.markdown(
    text,
    extensions=["tables", "fenced_code", "sane_lists", "attr_list", "toc"],
)

css = """
@page { size: A4; margin: 18mm 16mm; }
* { box-sizing: border-box; }
body {
  font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "SimSun", sans-serif;
  font-size: 13.5px;
  line-height: 1.75;
  color: #1f2328;
  margin: 0;
}
h1 { font-size: 23px; border-bottom: 2px solid #0b6bcb; padding-bottom: 8px; margin: 0 0 6px 0; color: #0b3d66; }
h2 { font-size: 19px; margin: 26px 0 10px 0; padding-bottom: 5px; border-bottom: 1px solid #d0d7de; color: #0b3d66; }
h3 { font-size: 16px; margin: 20px 0 8px 0; color: #0b3d66; }
p { margin: 6px 0; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 12.5px; }
th, td { border: 1px solid #c9d3dd; padding: 6px 9px; text-align: left; vertical-align: top; }
th { background: #eef3f8; font-weight: 600; color: #0b3d66; }
tr { page-break-inside: avoid; }
code { font-family: Consolas, "Courier New", monospace; background: #f2f4f7; padding: 1px 5px; border-radius: 3px; font-size: 12px; color: #c7254e; }
pre { background: #f6f8fa; border: 1px solid #d0d7de; border-radius: 6px; padding: 12px 14px; overflow-x: auto; page-break-inside: avoid; }
pre code { background: none; padding: 0; color: #24292e; font-size: 12px; }
blockquote { margin: 12px 0; padding: 8px 16px; border-left: 4px solid #0b6bcb; background: #eef4fb; color: #33475b; border-radius: 0 4px 4px 0; }
blockquote p { margin: 4px 0; }
blockquote ul, blockquote ol { margin: 4px 0 4px 0; padding-left: 20px; }
hr { border: none; border-top: 1px solid #d0d7de; margin: 24px 0; }
a { color: #0b6bcb; text-decoration: none; }
ul, ol { margin: 6px 0; padding-left: 24px; }
li { margin: 3px 0; }
strong { color: #0b3d66; }
"""

page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>招投标数据平台使用指南</title>
<style>{css}</style>
</head>
<body>
{body}
</body>
</html>"""

html_path.write_text(page, encoding="utf-8")
print("HTML written:", html_path)
