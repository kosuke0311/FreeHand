"""Render offline in real Chromium and verify the downloaded images, not just the toolbar."""
import json
import struct
from xml.etree import ElementTree

from browser_ui import click, key, review_screenshots
from repl_driver import wait_until
import test_web_timeline as timeline

page = timeline.page

CHART = """```mermaid
flowchart TD
    A[人間による工程完了判断]
    B[工程完了判定資料] --> A
    C[成果物作成状況] --> B
    D[レビュー結果] --> B
    E[テスト実行結果] --> B
    F[品質検証結果] --> B
    G[残課題・除外理由] --> B
    H[個別成果物・対象版] --> C
    I[レビュー記録] --> D
    J[テスト実行履歴] --> E
    K[エビデンス] --> E
    style A fill:#70AD47,color:#fff
    style B fill:#4472C4,color:#fff
```"""


def show(page, markdown):
    page.eval(f"log.replaceChildren(sayNode({json.dumps(markdown)}))")


def rendered(page):
    page.wait_for("document.querySelector('.diagram-status')?.hidden || "
                  "document.querySelector('.diagram-view')?.disabled", timeout=20)
    assert page.eval("document.querySelector('.diagram-preview img').naturalWidth > 0"), page.console_errors


def test_mermaid_renders_toggles_zooms_and_saves_offline(page, tmp_path):
    page.call("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(tmp_path)})
    page.eval("applyTheme('light'); freehandLanguage('ja')")
    show(page, CHART)
    rendered(page)
    assert page.eval("log.querySelector('pre').hidden && log.querySelector('.diagram-view').textContent === '図'")
    assert page.eval("!document.querySelector('.diagram-renderer').contentDocument")
    assert page.eval("!log.querySelector('.diagram-preview svg')")
    click(page, ".diagram-source")
    assert page.eval("log.querySelector('pre').innerText") == CHART.split("\n", 1)[1].rsplit("\n", 1)[0]
    click(page, ".diagram-view")
    click(page, ".diagram-preview")
    page.wait_for("document.querySelector('dialog.picture img')?.naturalWidth > 0 && "
                  "document.querySelector('.picture-zoom-in')?.disabled === false")
    click(page, ".picture-zoom-in")
    key(page, "Escape")
    page.wait_for("!$('dialog').open")
    for extension in ("svg", "png"):
        click(page, ".diagram-" + extension)
        file = tmp_path / ("diagram." + extension)
        wait_until(lambda: file.exists() and file.stat().st_size > 100, what=extension)
    svg = ElementTree.parse(tmp_path / "diagram.svg").getroot()
    assert "工程完了判定資料" in "".join(svg.itertext())
    assert svg.findall(".//{*}path") and not svg.findall(".//{*}foreignObject")
    png = (tmp_path / "diagram.png").read_bytes()
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert struct.unpack(">II", png[16:24]) == (int(svg.get("width")) * 2, int(svg.get("height")) * 2)
    page.eval("applyTheme('dark')")
    page.wait_for("""log.querySelector('[data-diagram]').getAttribute('aria-busy') === 'false'""")
    assert page.eval("decodeURIComponent(log.querySelector('.diagram-preview img').src).includes('#18181c')")
    review_screenshots(page, "mermaid-desktop")
    page.set_viewport(390, 844)
    assert page.eval("log.scrollWidth <= log.clientWidth + 1")
    review_screenshots(page, "mermaid-mobile")


def test_mermaid_streaming_keeps_the_selected_view_and_invalid_source(page):
    show(page, CHART[:-3])
    assert page.eval("!document.querySelector('.diagram-renderer') && !log.querySelector('pre').hidden")
    page.eval(f"renderMarkdown(log.querySelector('.say'), {json.dumps(CHART)})")
    rendered(page)
    click(page, ".diagram-source")
    page.eval(f"renderMarkdown(log.querySelector('.say'), {json.dumps(CHART + chr(10) + 'Done')})")
    assert page.eval("!log.querySelector('pre').hidden && log.querySelector('.diagram-preview').hidden")
    bad = "```mermaid\nflowchart TD\nA --> [\n```"
    page.eval(f"renderMarkdown(log.querySelector('.say'), {json.dumps(bad)})")
    page.wait_for("log.querySelector('.diagram-view')?.disabled")
    assert page.eval("!log.querySelector('pre').hidden && log.querySelector('code').textContent.endsWith('A --> [')")
    assert page.eval("!log.querySelector('.diagram-status').hidden && log.querySelector('.diagram-svg').hidden")
    show(page, "```python\nprint(1)\n```")
    assert page.eval("!log.querySelector('[data-diagram]') && !log.querySelector('pre').hidden")


def test_multiple_diagrams_in_markdown_preview_are_static_images(page):
    diagrams = """~~~Mermaid
sequenceDiagram
    Alice->>Bob: こんにちは
~~~

```mermaid
flowchart LR
    A[First] --> B[Last]
    click B "https://example.invalid"
```
"""
    data = {"kind": "text", "name": "notes.md", "text": diagrams, "size": len(diagrams)}
    page.eval(f"activeFile = {{sid:view.session, id:1, path:'notes.md', data:{json.dumps(data)}}}; "
              "fileTabs.push(activeFile); drawFilePreview()")
    page.wait_for("document.querySelectorAll('.preview-markdown .diagram-status').length === 2 && "
                  "[...document.querySelectorAll('.preview-markdown .diagram-view')].every(b => "
                  "b.disabled || b.closest('.code').querySelector('img').naturalWidth)")
    assert page.eval("document.querySelectorAll('.preview-markdown .diagram-preview:not([hidden])').length") == 2, (
        page.eval("document.querySelector('.preview-markdown')?.innerText"), page.console_errors)
    assert page.eval("!document.querySelector('.preview-markdown iframe, .preview-markdown a')")
    assert page.eval("""[...document.querySelectorAll('.diagram-preview img')].every(img => {
        const xml = new DOMParser().parseFromString(decodeURIComponent(img.src.split(',')[1]), 'image/svg+xml');
        return img.naturalWidth && xml.querySelector('text') && !xml.querySelector('script, foreignObject, a[href]')
          && !xml.querySelector('[href^="https:"]');
    })""")
    click(page, ".preview-mode")
    assert page.eval("!document.querySelector('.diagram-preview') && "
                     "document.querySelector('.preview-source code').textContent.includes('sequenceDiagram')")
