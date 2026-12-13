// Small helpers. Text is only ever added as text, never as markup.

export function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) {
    node.textContent = text;
  }
  if (className) {
    node.className = className;
  }
  return node;
}

export function replaceContent(id, ...children) {
  document.getElementById(id).replaceChildren(...children);
}

export function setText(id, text) {
  document.getElementById(id).textContent = text;
}

export function listItems(id, lines) {
  replaceContent(id, ...lines.map((line) => element("li", line)));
}

export function evidenceText(report, references) {
  return references.map((reference) => report.evidence_labels[reference] ?? reference).join("; ");
}
