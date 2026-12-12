// One offline renderer for the conversation and Markdown previews. No library load until a fence closes.
"use strict";
const bindDiagrams = (() => {
  let frame, queue = Promise.resolve();
  const system = matchMedia("(prefers-color-scheme: dark)");
  const dark = () => (document.documentElement.dataset.theme || (system.matches ? "dark" : "light")) === "dark";

  function render(text, dark) {
    return new Promise((resolve) => {
      const { port1, port2 } = new MessageChannel();
      const timeout = setTimeout(() => {
        frame.remove();
        frame = null;
        port1.close();
        resolve(null);
      }, 15000);
      port1.onmessage = ({ data }) => {
        clearTimeout(timeout);
        port1.close();
        resolve(data);
      };
      // The sandbox has an opaque origin. Its private reply port belongs to this request alone.
      const send = () => frame.contentWindow.postMessage({ text, dark }, "*", [port2]);
      if (frame) return send();
      frame = el("iframe", "diagram-renderer");
      frame.sandbox = "allow-scripts";
      frame.setAttribute("aria-hidden", "true");
      frame.tabIndex = -1;
      frame.src = "/diagram.html";
      frame.addEventListener("load", send, { once: true });
      document.body.append(frame);
    });
  }

  async function savePng(image) {
    const w = image.naturalWidth, h = image.naturalHeight;
    const scale = Math.min(2, 8192 / Math.max(w, h), Math.sqrt(16_000_000 / (w * h)));
    const canvas = el("canvas");
    canvas.width = Math.max(1, Math.round(w * scale));
    canvas.height = Math.max(1, Math.round(h * scale));
    canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((done) => canvas.toBlob(done));
    if (!blob) throw Error("Could not save PNG");
    saveBlob(blob, "diagram.png");
  }

  function attach(block) {
    const bar = block.querySelector(".code-bar"), tools = bar.querySelector(".code-tools");
    const pre = block.querySelector("pre"), wrap = tools.querySelector("[data-wrap]");
    const tabs = el("span", "diagram-tabs"), preview = el("button", "diagram-preview");
    const status = el("div", "diagram-status");
    const image = el("img");
    preview.type = "button";
    preview.append(image);
    preview.onclick = () => showPictures([{ url: image.src, title: "Mermaid", vector: true }], 0);
    bar.insertBefore(tabs, tools);
    block.append(status, preview);
    let svg, source = false, ready = false;
    const action = (parent, cls, label, handler) => {
      const button = el("button", cls, label);
      button.type = "button";
      button.onclick = handler;
      parent.append(button);
      return button;
    };
    const diagram = action(tabs, "diagram-view", "", () => { source = false; paint(); });
    const code = action(tabs, "diagram-source", "", () => { source = true; paint(); });
    const vector = action(tools, "diagram-svg", "SVG", () => {
      saveBlob(new Blob([svg], { type: "image/svg+xml" }), "diagram.svg");
    });
    const raster = action(tools, "diagram-png", "PNG", guard(() => savePng(image)));
    const expand = action(tools, "diagram-expand", "", preview.onclick);
    expand.append(icon("expand"));
    const translate = window.freehandTranslate;
    function paint() {
      const failed = svg === null;
      const showCode = source || failed;
      diagram.textContent = translate("Diagram", "图表");
      code.textContent = translate("Source", "源码");
      diagram.disabled = failed;
      diagram.setAttribute("aria-pressed", String(!showCode));
      code.setAttribute("aria-pressed", String(showCode));
      status.hidden = ready || (source && !failed);
      status.textContent = failed
        ? translate("Could not render Mermaid. Check the source.", "无法绘制 Mermaid 图表，请检查源码。")
        : translate("Rendering diagram…", "正在绘制图表…");
      pre.hidden = wrap.hidden = !showCode;
      preview.hidden = showCode || !ready;
      image.alt = translate("Enlarge diagram", "放大图表");
      preview.title = image.alt;
      vector.hidden = raster.hidden = expand.hidden = !ready || showCode;
      expand.title = image.alt;
      expand.setAttribute("aria-label", image.alt);
      vector.title = translate("Save as SVG", "保存为 SVG");
      raster.title = translate("Save as PNG", "保存为 PNG");
    }
    block.refreshDiagram = () => {
      const theme = dark();
      if (block.diagramDark === theme) return paint();
      block.diagramDark = theme;
      block.setAttribute("aria-busy", "true");
      vector.disabled = raster.disabled = true;
      const refresh = async () => {
        if (!block.isConnected || block.diagramDark !== theme) return;
        const text = pre.querySelector("code").textContent;
        const result = text.length <= 50000 && text.trim() ? await render(text, theme) : null;
        if (!block.isConnected || block.diagramDark !== theme) return;
        const stick = log.contains(block) && nearBottom();
        svg = result;
        ready = false;
        if (svg) {
          image.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
          try { await image.decode(); ready = true; } catch { svg = null; }
        }
        paint();
        if (stick && nearBottom()) toBottom();
      };
      // Mermaid has process-wide theme state and measures one diagram at a time.
      queue = queue.then(refresh).catch(() => { svg = null; ready = false; paint(); }).finally(() => {
        if (block.diagramDark !== theme) return;
        vector.disabled = raster.disabled = false;
        block.setAttribute("aria-busy", "false");
      });
    };
    paint();
    block.refreshDiagram();
  }

  const refresh = () => document.querySelectorAll(".code[data-diagram]").forEach(b => b.refreshDiagram?.());
  new MutationObserver(refresh).observe(document.documentElement, {
    attributes: true, attributeFilter: ["data-theme"],
  });
  system.addEventListener("change", refresh);
  window.addEventListener("freehand-language", refresh);
  return (node) => {
    for (const block of node.querySelectorAll(".code[data-diagram]")) if (!block.refreshDiagram) attach(block);
  };
})();
