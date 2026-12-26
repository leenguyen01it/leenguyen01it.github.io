# /// script
# requires-python = ">=3.12"
# dependencies = ["markdown==3.11.5", "pymdown-extensions==14.0.1", "pygments==2.21.1"]
# ///
"""Build the AI Agent & Automation guide. Usage: uv run data/ai-agent/build_guide.py [--pdf]

Sources: *.md in this folder, in the order of CHAPTERS. Each file starts with one `# Title`.
Mermaid blocks are rendered once with headless Chrome (needs internet) and cached in diagrams/,
so the published page has inline SVG and loads no external script.
"""
import hashlib, html, json, os, re, subprocess, sys, tempfile
import markdown

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = 'Kien-thuc-AI-Agent-Automation.html'
TITLE = 'Kiến thức AI Agent &amp; AI Automation Engineering'
MERMAID = 'https://cdn.jsdelivr.net/npm/mermaid@13.0.0/dist/mermaid.min.js'
CHAPTERS = ['00-intro', '01-python', '02-llm-fundamentals', '03-llm-api', '04-context-engineering', '05-agent-loop',
            '06-rag', '07-langgraph', '08-mcp', '09-multi-agent-harness', '10-automation', '11-security',
            '12-evaluation', '13-observability', '14-docker-cicd', '15-review', 'checklist', 'glossary']
anchor = lambda name: re.sub(r'^\d+-', '', name)
FENCE = re.compile(r'^```mermaid\n(.*?)^```$', re.S | re.M)


def chrome(*args):
    return subprocess.run(['google-chrome', '--headless', '--disable-gpu', *args],
                          check=True, capture_output=True, text=True).stdout


def temp_html(content):
    with tempfile.NamedTemporaryFile('w', suffix='.html', delete=False, encoding='utf-8') as f:
        f.write(content)
    return f.name


def svg_path(src):
    return os.path.join(HERE, 'diagrams', hashlib.md5(src.encode()).hexdigest()[:10] + '.svg')


def render_diagrams(sources):
    todo = [s for s in sources if not os.path.exists(svg_path(s))]
    if not todo:
        return
    os.makedirs(os.path.join(HERE, 'diagrams'), exist_ok=True)
    data = json.dumps([['m' + os.path.basename(svg_path(s))[:-4], s] for s in todo]).replace('<', '\\u003c')
    tmp = temp_html(f'''<!doctype html><meta charset="utf-8"><body><script src="{MERMAID}"></script><script>
mermaid.initialize({{startOnLoad:false, theme:"neutral", fontFamily:"Inter, Segoe UI, system-ui, Roboto, sans-serif"}});
(async () => {{ for (const [id, src] of {data}) {{ const {{svg}} = await mermaid.render(id, src);
  const d = document.createElement("div"); d.className = "out"; d.innerHTML = svg; document.body.append(d); }} }})();
</script>''')
    dom = chrome('--virtual-time-budget=60000', '--dump-dom', 'file://' + tmp)
    os.unlink(tmp)
    svgs = re.findall(r'<div class="out">(<svg.*?</svg>)</div>', dom, re.S)
    assert len(svgs) == len(todo), f'rendered {len(svgs)}/{len(todo)} diagrams'
    for src, svg in zip(todo, svgs):
        open(svg_path(src), 'w', encoding='utf-8').write(svg)


def convert(name, text):
    figures = []

    def figure(m):
        figures.append(open(svg_path(m.group(1)), encoding='utf-8').read())
        return f'\n\nDIAGRAM{len(figures) - 1}END\n\n'

    text = FENCE.sub(figure, text)
    text = re.sub(r'\]\(([\w-]+)\.md\)', lambda m: f'](#{anchor(m.group(1))})', text)
    out = markdown.markdown(text, extensions=['tables', 'md_in_html', 'pymdownx.superfences', 'pymdownx.highlight', 'pymdownx.tasklist'],
                            extension_configs={'pymdownx.highlight': {'css_class': 'hl'}})
    # one page: file title -> h2, sections -> h3, ...
    out = re.sub(r'<(/?)h([1-3])>', lambda m: f'<{m.group(1)}h{int(m.group(2)) + 1}>', out)
    out = out.replace('<h2>', f'<h2 id="{anchor(name)}">', 1)
    out = re.sub(r'<div class="hl">(?:<span class="filename">(.*?)</span>)?<pre>(?:<span></span>)?(.*?)</pre></div>',
                 lambda m: '<div class="code">' + (f'<span class="lang">{m.group(1)}</span>' if m.group(1) else '')
                 + f'<pre class="hl">{m.group(2)}</pre></div>', out, flags=re.S)
    out = re.sub(r'<td>.*?</td>', lambda m: m.group(0).replace(r'\|', '|'), out, flags=re.S)  # escaped pipe inside `code`
    out = out.replace('<table>', '<div class="tbl"><table>').replace('</table>', '</table></div>')
    out = re.sub(r'<blockquote>\s*(.*?)\s*</blockquote>', r'<div class="upd">\1</div>', out, flags=re.S)
    out = out.replace('<details>', '<details class="qa">').replace(' disabled="disabled"', '').replace(' disabled', '')
    out = re.sub(r'<p>DIAGRAM(\d+)END</p>', lambda m: f'<figure class="diagram">{figures[int(m.group(1))]}</figure>', out)
    assert 'DIAGRAM' not in out and '```' not in out, name
    return out


texts = {c: open(os.path.join(HERE, c + '.md'), encoding='utf-8').read() for c in CHAPTERS}
render_diagrams([s for t in texts.values() for s in FENCE.findall(t)])
body = '\n'.join(convert(c, t) for c, t in texts.items())
ids = set(re.findall(r' id="([^"]+)"', body))
missing = {h for h in re.findall(r'<a href="#([^"]+)"', body) if h not in ids}
assert not missing, f'broken links: {missing}'

base = open(os.path.join(ROOT, 'giao-trinh-python-ai-engineer.html'), encoding='utf-8').read()
style = base[base.index('<style>'):base.index('</style>')] + '''
h4{font-size:16.5px;margin:28px 0 8px;color:#1f2328}
.upd p{margin:0} .upd p+p{margin-top:8px}
.upd+.upd{margin-top:8px}
figure.diagram svg{margin:0 auto}
details.qa{background:#fff;border:1px solid var(--line);border-radius:10px;margin:8px 0;padding:0 16px}
details.qa summary{cursor:pointer;padding:12px 0;font-weight:600;list-style:none}
details.qa summary::-webkit-details-marker{display:none}
details.qa summary::before{content:"▸ ";color:var(--accent)} details.qa[open] summary::before{content:"▾ "}
details.qa[open]{padding-bottom:6px}
ul.task-list{list-style:none;padding-left:0}
li.task-list-item label{display:flex;gap:8px;align-items:flex-start;cursor:pointer}
li.task-list-item input{margin-top:7px;flex:none}
li.task-list-item:has(input:checked){color:var(--muted)}
@media print{
  main>h2:not(:first-of-type){break-before:page} h4{font-size:11pt;break-after:avoid}
  figure.diagram{break-inside:avoid;border:none;padding:0} figure.diagram svg{max-height:200mm}
  details.qa{break-inside:avoid;border:none;border-bottom:1px solid var(--line);border-radius:0;padding:0}
  details.qa summary::before{content:""} details.qa summary{padding:8px 0 2px}
}
'''
script = '''<script>
document.querySelectorAll('.task-list-item').forEach(li => {
  const c = li.querySelector('input'), label = document.createElement('label'), text = document.createElement('span');
  const k = 'ai-agent-check:' + li.textContent.trim();
  c.remove(); text.append(...li.childNodes); label.append(c, text); li.append(label);
  try { c.checked = localStorage.getItem(k) === '1'; } catch (e) {}
  c.addEventListener('change', () => { try { localStorage.setItem(k, c.checked ? '1' : '0'); } catch (e) {} });
});
</script>'''
toc = ''.join(f'<a href="#{i}">{t}</a>' for i, t in re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body))
page = ('<!DOCTYPE html>\n<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<title>{TITLE}</title>\n{style}</style></head>\n'
        f'<body><div class="wrap"><nav><details id="toc" open><summary class="t">Mục lục</summary>{toc}</details></nav>\n'
        '<script>if(matchMedia("(max-width:900px)").matches)document.getElementById("toc").removeAttribute("open")</script><main>\n'
        f'<h1 id="top">{TITLE}</h1>\n<p><time datetime="2026-12-26">2026-12-26</time> · Từ LLM, agent, RAG đến security và evaluation · '
        f'{body.count("<details class")} câu hỏi có đáp án</p>\n' + body + '\n</main></div>\n' + script + '\n</body>\n</html>\n')
open(os.path.join(ROOT, OUT), 'w', encoding='utf-8').write(page)
print(f'{OUT}: {len(page) // 1024} KB, {len(CHAPTERS)} sections, {body.count("<figure")} diagrams, {body.count("<details class")} qa')

if '--pdf' in sys.argv:
    tmp = temp_html(page.replace('<details class="qa">', '<details class="qa" open>'))
    pdf = os.path.join(ROOT, 'pdf', OUT.replace('.html', '.pdf'))
    chrome('--no-pdf-header-footer', f'--print-to-pdf={pdf}', 'file://' + tmp)
    os.unlink(tmp)
    print('PDF:', pdf)
