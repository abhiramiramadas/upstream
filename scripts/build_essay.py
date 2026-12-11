"""Render docs/launch-essay.md into the site's essay page (docs/essay/index.html).

    pip install markdown
    python scripts/build_essay.py
    python scripts/build_essay.py methodology   # eval/METHODOLOGY.md + eval/results.md -> docs/methodology/

Edit the Markdown, run this, commit both files.
"""
from pathlib import Path
import html
import re
import sys
import markdown

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://abhiramiramadas.github.io/upstream/"
PAGE = sys.argv[1] if len(sys.argv) > 1 else "essay"
if PAGE == "methodology":
    SRC = ROOT / "eval" / "METHODOLOGY.md"
    text = SRC.read_text(encoding="utf-8")
    results = ROOT / "eval" / "results.md"
    if results.exists():   # current numbers go on the page under the method
        r = results.read_text(encoding="utf-8")
        r = re.sub(r"^# .+\n", "", r, count=1, flags=re.M).replace("[METHODOLOGY.md](METHODOLOGY.md)", "this page")
        text += "\n\n# Latest results\n\n" + r
    # links that are relative to eval/ in the repo point at GitHub on the site
    text = re.sub(r"\]\((?!http|#)([^)]+)\)", r"](https://github.com/abhiramiramadas/upstream/blob/main/eval/\1)", text)
    text = text.replace("\n# Latest results", "\n## Latest results")
else:
    SRC = ROOT / "docs" / "launch-essay.md"
    text = SRC.read_text(encoding="utf-8")
OUT = ROOT / "docs" / PAGE / "index.html"

title = re.search(r"^# (.+)$", text, re.M).group(1).strip()
body_md = re.sub(r"^# .+\n", "", text, count=1, flags=re.M).strip()
byline_match = re.match(r"\*\*(.+?)\*\*\s*\n", body_md)
byline = byline_match.group(1) if byline_match else ""
if byline_match:
    body_md = body_md[byline_match.end():].strip()
first_para = re.sub(r"[*_`\[\]]|\(http[^)]*\)", "", body_md.split("\n\n")[0]).strip()
description = (first_para[:180] + "…") if len(first_para) > 180 else first_para
body = markdown.markdown(body_md, extensions=["extra", "sane_lists"])
body = re.sub(r'<a href="(http[^"]+)"', r'<a href="\1" target="_blank" rel="noopener"', body)
words = len(re.findall(r"\w+", body_md))

page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{html.escape(title)} · UPSTREAM</title>
<meta name="description" content="{html.escape(description)}" />
<meta property="og:type" content="article" />
<meta property="og:site_name" content="UPSTREAM" />
<meta property="og:title" content="{html.escape(title)}" />
<meta property="og:description" content="{html.escape(description)}" />
<meta property="og:url" content="{SITE}{PAGE}/" />
<meta property="og:image" content="{SITE}media/og.png" />
<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:title" content="{html.escape(title)}" />
<meta name="twitter:description" content="{html.escape(description)}" />
<meta name="twitter:image" content="{SITE}media/og.png" />
<link rel="alternate" type="application/rss+xml" title="UPSTREAM alerts" href="{SITE}data/alerts.xml" />
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=DM+Sans:opsz,wght@9..40,400;9..40,500;9..40,600&family=Space+Grotesk:wght@600;700&display=swap" rel="stylesheet" />
<style>
:root{{color-scheme:dark;--bg:#0b0f18;--ink:#e8eaf1;--soft:#c4cad6;--muted:#8993a7;--line:#242d3e;--acc:#a78bfa;--acc2:#c7baff}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font:18px/1.75 'DM Sans',system-ui,sans-serif;-webkit-font-smoothing:antialiased}}
a{{color:var(--acc2);text-underline-offset:3px}}
.nav{{border-bottom:1px solid var(--line);position:sticky;top:0;background:rgba(11,15,24,.85);backdrop-filter:blur(10px);z-index:2}}
.nav div{{max-width:1040px;margin:0 auto;padding:0 20px;height:60px;display:flex;align-items:center;gap:20px}}
.brand{{font:700 15px 'Space Grotesk';letter-spacing:.14em;color:var(--ink);text-decoration:none;margin-right:auto}}
.nav a.link{{color:var(--muted);text-decoration:none;font-size:14px}}.nav a.link:hover{{color:var(--ink)}}
.btn{{display:inline-block;background:var(--acc);color:#120d24;text-decoration:none;font:600 14px 'DM Sans';padding:9px 16px;border-radius:9px}}
article{{max-width:700px;margin:0 auto;padding:64px 20px 40px}}
h1{{font:700 clamp(34px,5.4vw,52px)/1.06 'Space Grotesk';letter-spacing:-.03em;margin:0 0 18px;text-wrap:balance}}
.meta{{color:var(--muted);font-size:15px;margin-bottom:44px}}
h2{{font:600 27px/1.2 'Space Grotesk';letter-spacing:-.015em;margin:52px 0 14px}}
p,li{{color:var(--soft)}}p{{margin:0 0 20px}}
strong{{color:var(--ink)}}
ol,ul{{padding-left:1.3em;margin:0 0 22px}}li{{margin:6px 0}}
code{{font:15px ui-monospace,SFMono-Regular,Menlo,monospace;background:#151b2a;border:1px solid var(--line);padding:1px 6px;border-radius:5px;color:var(--ink)}}
blockquote{{margin:24px 0;padding:4px 0 4px 20px;border-left:3px solid var(--acc);color:var(--ink)}}
table{{width:100%;border-collapse:collapse;font-size:15px;margin:18px 0;display:block;overflow-x:auto}}th,td{{padding:7px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}th{{color:var(--muted);font-weight:600}}td:not(:first-child){{white-space:nowrap}}details{{margin:16px 0;color:var(--soft)}}summary{{cursor:pointer;color:var(--acc2)}}
.cta{{max-width:700px;margin:10px auto 72px;padding:26px 24px;border:1px solid #3a3462;border-radius:14px;background:#14122a;display:flex;flex-wrap:wrap;gap:16px;align-items:center;justify-content:space-between}}
.cta p{{margin:0;color:var(--ink);font-size:17px}}.cta span{{display:block;color:var(--muted);font-size:14px}}
footer{{border-top:1px solid var(--line);color:var(--muted);font-size:14px;text-align:center;padding:26px 20px}}
@media(max-width:600px){{body{{font-size:17px}}.nav a.link{{display:none}}.cta{{margin:10px 16px 56px}}}}
</style>
  <script defer src="https://abhi-radar.vercel.app/r.js" data-site="upstream"></script>
</head>
<body>
<nav class="nav"><div><a class="brand" href="../">UPSTREAM</a><a class="link" href="https://github.com/abhiramiramadas/upstream">GitHub</a><a class="link" href="../data/alerts.xml">RSS</a><a class="btn" href="../app/">Open the dashboard</a></div></nav>
<article>
<h1>{html.escape(title)}</h1>
<div class="meta">{html.escape(byline.replace("@", ""))} · {max(1, round(words / 230))} min read</div>
{body}
</article>
<div class="cta"><p>See this week's signals<span>Free, nothing to install, updated every 6 hours.</span></p><a class="btn" href="../app/">Open the live dashboard</a></div>
<footer>UPSTREAM · <a href="../">Home</a> · <a href="https://github.com/abhiramiramadas/upstream">Source on GitHub</a> · <a href="../data/alerts.xml">Alerts feed</a></footer>
</body>
</html>
"""
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(page, encoding="utf-8")
print(f"wrote {OUT.relative_to(ROOT)} ({words} words)")
