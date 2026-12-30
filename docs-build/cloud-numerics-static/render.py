"""Build the Cloud Numerics Markdown as one portable, static HTML guide."""
from html import escape
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.parse import unquote

import markdown
from pygments.formatters import HtmlFormatter

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "WritingSamples" / "CloudNumerics"
URL = "https://reidgray.github.io/public/WritingSamples/CloudNumerics/"
SOURCE_URL = "https://github.com/reidgray/public/blob/main/WritingSamples/CloudNumerics/CloudNumerics.md"
TITLE = 'Microsoft Codename "Cloud Numerics"'
DESCRIPTION = ("Original developer guide by Reid Gray covering C#, .NET, distributed arrays, "
               "numerical computing, parallel programming, and deployment on Windows Azure.")
NOTE = re.compile(r"(?m)^> \[!NOTE\][ \t]*\n((?:>[^\n]*(?:\n|$))+)")
PUBLISHED_LINK = f"[Read the rendered HTML guide with navigation]({URL})"

CSS = """
:root{color-scheme:light;--ink:#262b32;--muted:#53606f;--line:#dce1e7;--surface:#f6f8fa;--accent:#2156a5;--sidebar:19.5rem}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:1.25rem}
body{margin:0;background:#fff;color:var(--ink);font:16px/1.65 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;overflow-wrap:anywhere}
a{color:var(--accent);text-decoration:underline;text-underline-offset:.16em}a:hover{color:#153d78}
a:focus-visible,button:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:3px;border-radius:2px}
.skip{position:absolute;left:1rem;top:-5rem;background:white;padding:.5rem 1rem;z-index:5}.skip:focus{top:1rem}
.layout{display:grid;grid-template-columns:var(--sidebar) minmax(0,1fr);min-height:100vh}
.sidebar{position:sticky;top:0;height:100vh;overflow-y:auto;overscroll-behavior:contain;background:var(--surface);border-right:1px solid var(--line);padding:1.5rem 1.15rem;scrollbar-width:thin}
.portfolio-link{display:inline-block;font-size:.82rem;font-weight:600;color:var(--accent);margin-bottom:1.3rem;text-decoration:none}
.toc-label{margin:0 0 .65rem;font-size:1rem;font-weight:650;color:#222c38}
.toc-label:focus-visible{outline:2px solid var(--accent)}
.toc-list,.toc-list ul{list-style:none;margin:0;padding:0}
.toc-list ul{margin-left:.9rem;border-left:1px solid #d8dfe8;padding-left:.65rem}
.toc-list li{margin:.12rem 0}
.toc-list a{display:block;padding:.3rem .42rem;font-size:.84rem;line-height:1.4;color:#3d4c5e;text-decoration:none;border-radius:3px}
.toc-list>li>a{font-weight:600;color:#243449}
.toc-list a:hover{background:#e8edf3;color:#153d78}
.toc-list a[aria-current="location"]{color:#154785;background:#e1ebf7;font-weight:650;box-shadow:inset 3px 0 #2156a5}
main{min-width:0;width:100%;max-width:68rem;margin:0 auto;padding:2rem clamp(1.1rem,4vw,3.7rem) 4rem}
.eyebrow{display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap;margin:0 0 .85rem;font-size:.82rem;color:var(--muted)}
.eyebrow a{font-weight:500}
article h1{font-size:clamp(1.8rem,3.15vw,2.3rem);line-height:1.22;font-weight:600;letter-spacing:-.025em;margin:.1rem 0 1.4rem;border-bottom:1px solid var(--line);padding-bottom:.85rem}
article h2{font-size:1.55rem;line-height:1.3;margin:2.35rem 0 .8rem;font-weight:600;border-bottom:1px solid var(--line);padding-bottom:.4rem}
article h3{font-size:1.21rem;line-height:1.35;margin:1.75rem 0 .65rem;font-weight:650}
article h4{font-size:1.04rem;margin:1.3rem 0 .6rem;font-weight:650}
article p{margin:0 0 .95rem}article ul,article ol{padding-left:1.6rem;margin:0 0 1rem}article li{margin:.25rem 0}article li>p{margin:.45rem 0}article li ul,article li ol{margin:.2rem 0 .4rem}
article img{display:block;max-width:100%;height:auto;margin:.8rem 0;object-fit:contain}
article blockquote{border-left:3px solid var(--line);color:var(--muted);margin:1rem 0;padding:.1rem 1rem}
.table-wrap{max-width:100%;overflow-x:auto;margin:1rem 0 1.3rem}
article table{border-collapse:collapse;width:100%;font-size:.91rem;line-height:1.5}
article th,article td{border:1px solid var(--line);padding:.6rem .7rem;vertical-align:top;text-align:left}
article th{background:#e9eef3;color:#273748;font-weight:650}
article tbody tr:nth-child(even){background:#f8fafb}
article code,article pre{font: .89rem/1.55 ui-monospace,SFMono-Regular,Consolas,"Liberation Mono",monospace}
article :not(pre)>code{background:#eef1f4;padding:.12rem .3rem;border-radius:3px}
article pre{margin:0;padding:1rem;overflow-x:auto;max-width:100%;white-space:pre;tab-size:4;overflow-wrap:normal}
article .highlight{margin:1rem 0;border:1px solid var(--line);border-radius:5px;background:#f6f8fa;min-width:0}
.admonition{margin:1rem 0 1.2rem;padding:.8rem 1rem .7rem;border:1px solid #cbd9ea;border-left:4px solid #4777ad;background:#f3f7fc;border-radius:3px}
.admonition-title{font-weight:650;color:#213e65;margin-bottom:.3rem}
.admonition p:last-child{margin-bottom:0}
#toc-toggle{display:none}
@media(max-width:800px){
 .layout{display:block}.sidebar{height:auto;position:static;padding:1rem;max-height:none;border-right:0;border-bottom:1px solid var(--line);overflow:visible}
 .portfolio-link{margin-bottom:.55rem}.toc-label{display:none}
 #toc-toggle{display:block;border:1px solid #c8d2df;color:#243449;background:#fff;font:inherit;font-weight:600;border-radius:4px;padding:.48rem .7rem;width:100%;text-align:left;cursor:pointer}
 .toc-list{margin-top:.6rem;max-height:50vh;overflow-y:auto}.toc-list[hidden]{display:none}
 main{padding:1.35rem 1rem 3rem}.eyebrow{margin-bottom:.7rem}article h2{font-size:1.35rem}
}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
@media print{.layout{display:block}.sidebar,.eyebrow,.skip{display:none}main{max-width:none;padding:0}article h2,article h3{break-after:avoid}article img,article table,article pre{break-inside:avoid}article pre{white-space:pre-wrap}}
"""

SCRIPT = """
(() => {
  const nav = document.getElementById('toc-list');
  const toggle = document.getElementById('toc-toggle');
  const links = [...nav.querySelectorAll('a[href^="#"]')];
  const targets = links.map(link => document.getElementById(decodeURIComponent(link.hash.slice(1))));
  const mobile = matchMedia('(max-width:800px)');
  function setMenu(open) {
    nav.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
  }
  function resetMenu() { setMenu(!mobile.matches); }
  toggle.addEventListener('click', () => setMenu(nav.hidden));
  mobile.addEventListener('change', resetMenu);
  resetMenu();
  let active = -1, scheduled = false;
  function track() {
    scheduled = false;
    let current = -1;
    for (let i = 0; i < targets.length; i++) {
      if (targets[i] && targets[i].getBoundingClientRect().top <= 50) current = i;
    }
    if (current === active) return;
    if (active >= 0) links[active].removeAttribute('aria-current');
    active = current;
    if (active >= 0) {
      links[active].setAttribute('aria-current', 'location');
      if (!mobile.matches) {
        const item = links[active].getBoundingClientRect();
        const viewport = sidebar.getBoundingClientRect();
        if (item.top < viewport.top + 8) sidebar.scrollTop += item.top - viewport.top - 8;
        else if (item.bottom > viewport.bottom - 8) sidebar.scrollTop += item.bottom - viewport.bottom + 8;
      }
    }
  }
  // Only scroll the sidebar, not the document, when synchronizing the active item.
  const sidebar = document.getElementById('sidebar');
  function onScroll() {
    if (!scheduled) { scheduled = true; requestAnimationFrame(track); }
  }
  addEventListener('scroll', onScroll, {passive:true});
  addEventListener('resize', onScroll, {passive:true});
  for (const link of links) link.addEventListener('click', () => { if (mobile.matches) setMenu(false); });
  track();
})();
"""

def format_notes(match):
    lines = [line.removeprefix(">").removeprefix(" ") for line in match.group(1).splitlines()]
    return "!!! note\n" + "\n".join("    " + line if line else "" for line in lines) + "\n"

def normalize_ordered_lists(source):
    """Separate GFM step markers from preceding indented screenshots or notes.

    Python-Markdown otherwise treats some consecutive numbered steps as lazy
    paragraph continuations. Insert presentation-only blank lines outside
    fenced code blocks while keeping the Markdown source unchanged.
    """
    lines = []
    in_fence = False
    count = 0
    for line in source.splitlines(keepends=True):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        step = re.match(r"^( *)\d+\. ", line)
        if step and not in_fence:
            count += 1
            if lines:
                previous = lines[-1]
                indent = len(previous) - len(previous.lstrip(" "))
                if previous.strip() and indent > len(step[1]):
                    lines.append("\n")
        lines.append(line)
    return "".join(lines), count

def navigation(tokens, root=True):
    items = []
    for token in tokens:
        item = f'<li><a href="#{escape(token["id"], quote=True)}">{escape(token["name"])}</a>'
        if token["children"]:
            item += navigation(token["children"], root=False)
        items.append(item + "</li>")
    attrs = ' class="toc-list" id="toc-list"' if root else ""
    return "<ul" + attrs + ">\n" + "\n".join(items) + "\n</ul>"

class Verify(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.fragments = []
        self.headings = []
        self.images = []
        self.classes = []
        self.list_stack = []
        self.ordered_items = 0
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            if attrs["id"] in self.ids:
                raise ValueError(f'Duplicate ID: {attrs["id"]}')
            self.ids.add(attrs["id"])
        if re.fullmatch(r"h[1-6]", tag):
            self.headings.append(tag)
        if tag == "a" and attrs.get("href", "").startswith("#"):
            self.fragments.append(unquote(attrs["href"][1:]))
        if tag == "img":
            self.images.append(attrs["src"])
        self.classes.extend(attrs.get("class", "").split())
        if tag in ("ol", "ul"):
            self.list_stack.append(tag)
        elif tag == "li" and self.list_stack and self.list_stack[-1] == "ol":
            self.ordered_items += 1

    def handle_endtag(self, tag):
        if tag in ("ol", "ul"):
            self.list_stack.pop()

def main():
    original = (SAMPLE / "CloudNumerics.md").read_text(encoding="utf-8").replace(PUBLISHED_LINK+"\n\n", "")
    normalized, expected_steps = normalize_ordered_lists(original)
    prepared = NOTE.sub(format_notes, normalized)
    md = markdown.Markdown(
        extensions=["admonition", "tables", "toc", "pymdownx.magiclink",
                    "pymdownx.highlight", "pymdownx.superfences"],
        extension_configs={"toc": {"toc_depth": "2-4"}},
        output_format="html5",
    )
    body = md.convert(prepared)
    body = body.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")
    toc = navigation(md.toc_tokens)
    preview = URL + "images/numerics-azure.jpg"
    page = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(TITLE)} | Reid Gray</title>
<meta name="description" content="{escape(DESCRIPTION, quote=True)}">
<link rel="canonical" href="{URL}">
<meta property="og:type" content="article">
<meta property="og:title" content="{escape(TITLE, quote=True)}">
<meta property="og:description" content="{escape(DESCRIPTION, quote=True)}">
<meta property="og:url" content="{URL}">
<meta property="og:image" content="{preview}">
<meta property="og:image:alt" content="Original Cloud Numerics diagram showing the Windows Azure execution architecture.">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{escape(TITLE, quote=True)}">
<meta name="twitter:description" content="{escape(DESCRIPTION, quote=True)}">
<meta name="twitter:image" content="{preview}">
<style>{CSS}
{HtmlFormatter(style="default").get_style_defs(".highlight")}
</style>
</head>
<body>
<a class="skip" href="#content">Skip to article</a>
<div class="layout">
  <aside class="sidebar" id="sidebar">
    <a class="portfolio-link" href="../../">GlidePhase writing portfolio</a>
    <nav aria-label="Table of contents">
      <div class="toc-label">Table of Contents</div>
      <button type="button" id="toc-toggle" aria-controls="toc-list" aria-expanded="true">Table of Contents</button>
      {toc}
    </nav>
  </aside>
  <main id="content">
    <div class="eyebrow"><span>Technical writing sample</span><a href="{SOURCE_URL}">Markdown source on GitHub</a></div>
    <article>
{body}
    </article>
  </main>
</div>
<script>{SCRIPT}</script>
</body>
</html>
'''
    parser = Verify()
    parser.feed(page)
    expected_headings = len(re.findall(r"(?m)^#{1,6} +.+$", original))
    expected_notes = len(re.findall(r"(?m)^> \[!NOTE\]", original))
    expected_code = len(re.findall(r"(?m)^\x60{3}csharp\b", original))
    expected_images = re.findall(r"!\[[^\]]*\]\((images/[^)]+)\)", original)
    if parser.ordered_items != expected_steps:
        raise ValueError(f"Ordered list step mismatch: {parser.ordered_items} of {expected_steps}")
    if len(parser.headings) != expected_headings:
        raise ValueError("Heading count mismatch")
    if parser.classes.count("admonition") != expected_notes:
        raise ValueError("Note count mismatch")
    if parser.classes.count("highlight") != expected_code:
        raise ValueError("C# listing count mismatch")
    if sorted(parser.images) != sorted(expected_images):
        raise ValueError("Image references changed")
    broken = sorted({anchor for anchor in parser.fragments if anchor and anchor not in parser.ids})
    if broken:
        raise ValueError(f"Broken section links: {broken}")
    for path in parser.images:
        if not (SAMPLE / path).is_file():
            raise ValueError(f"Image missing: {path}")
    (SAMPLE / "index.html").write_text(page, encoding="utf-8")
    print(f"Verified {expected_headings} headings, {expected_notes} notes, {expected_code} code examples, "
          f"{len(parser.images)} image references, {parser.ordered_items} ordered steps, "
          f"and {len(parser.fragments)} internal links.")

if __name__ == "__main__":
    main()
