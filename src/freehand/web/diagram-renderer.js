// Runs only in the sandbox. Return a static image, never markup to insert into the app's document.
"use strict";

mermaid.initialize({ startOnLoad: false });

function staticDiagram(source, dark) {
  // Mermaid can emit xlink:href without declaring the prefix when serializing from an HTML document.
  const xml = `<root xmlns:xlink="http://www.w3.org/1999/xlink">${source}</root>`;
  const doc = new DOMParser().parseFromString(xml, "image/svg+xml");
  const svg = doc.documentElement.firstElementChild;
  if (svg?.localName !== "svg" || doc.querySelector("parsererror")) throw Error("Invalid SVG");
  const { x, y, width, height } = svg.viewBox.baseVal;
  if (!(width > 0 && height > 0)) throw Error("Missing diagram bounds");

  // Standalone downloads must also be inert. Only fragment references (e.g. arrow markers) stay in the image.
  const allowed = new Set(("svg g title desc defs symbol use path line polyline polygon rect circle ellipse text " +
    "tspan textPath marker clipPath mask pattern linearGradient radialGradient stop style a").split(" "));
  const external = /@import|@font-face|url\s*\(\s*(?!['"]?#)|\\/i;
  for (const node of [svg, ...svg.querySelectorAll("*")]) {
    if (!allowed.has(node.localName) || node.namespaceURI !== svg.namespaceURI) {
      node.remove();
      continue;
    }
    if (node.localName === "style" && external.test(node.textContent)) node.remove();
    for (const attr of [...node.attributes]) {
      const key = attr.localName.toLowerCase();
      if (key.startsWith("on") || key === "base" || (key === "href" && !attr.value.startsWith("#"))
          || external.test(attr.value)) node.removeAttributeNode(attr);
    }
  }
  // Give the picture viewer and canvas intrinsic dimensions independent of the width of the chat column.
  svg.removeAttribute("style");
  svg.setAttribute("width", Math.ceil(width));
  svg.setAttribute("height", Math.ceil(height));
  const background = doc.createElementNS(svg.namespaceURI, "rect");
  for (const [name, value] of Object.entries({ x, y, width, height, fill: dark ? "#18181c" : "#fff" })) {
    background.setAttribute(name, value);
  }
  svg.prepend(background);
  return new XMLSerializer().serializeToString(svg);
}

window.addEventListener("message", async ({ source, data, ports }) => {
  if (source !== parent || !ports[0]) return;
  try {
    const { text, dark } = data;
    mermaid.initialize({
      startOnLoad: false, securityLevel: "strict", suppressErrorRendering: true,
      theme: dark ? "dark" : "default", htmlLabels: false,
      flowchart: { wrappingWidth: 240, nodeSpacing: 32 },
      fontFamily: 'system-ui, "Yu Gothic UI", sans-serif',
      secure: [...Object.keys(mermaid.mermaidAPI.defaultConfig), "secure", "themeCSS", "htmlLabels"],
    });
    const { svg } = await mermaid.render("diagram", text);
    ports[0].postMessage(staticDiagram(svg, dark));
  } catch {
    ports[0].postMessage(null);
  } finally {
    document.body.replaceChildren();
  }
});
