export const GREETING_LIMIT = 2000;

// Match Django's visible-text extraction, rather than counting HTML or UTF-16 units.
export function greetingText(html: string): string {
  if (!html || typeof DOMParser === "undefined") return "";
  const document = new DOMParser().parseFromString(html, "text/html");
  let text = "";
  function visit(node: Node) {
    if (node.nodeType === Node.TEXT_NODE) text += node.textContent ?? "";
    else {
      if (node.nodeName === "BR") text += "\n";
      node.childNodes.forEach(visit);
      if (["P", "LI"].includes(node.nodeName) && text && !text.endsWith("\n")) text += "\n";
    }
  }
  document.body.childNodes.forEach(visit);
  return text.replace(/\n+$/, "");
}

const segmenter = new Intl.Segmenter(undefined, { granularity: "grapheme" });
export function greetingLength(html: string): number {
  return Array.from(segmenter.segment(greetingText(html))).length;
}

export function isHttpLink(value: string): boolean {
  if (!/^https?:\/\//i.test(value) || /[\s\u0000-\u001f\u007f]/u.test(value)) return false;
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) && Boolean(url.hostname);
  } catch { return false; }
}
