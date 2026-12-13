// The findings list, its filters, and jumping to a finding from elsewhere on the page.
import { element, evidenceText, replaceContent, setText } from "./dom.js";

const SEVERITIES = ["High", "Medium", "Low", "Informational"];
const GENERAL = "general"; // findings that belong to no single platform

let currentReport = null;

function option(value, label) {
  const node = element("option", label);
  node.value = value;
  return node;
}

function findingCard(report, finding) {
  const article = element("article", null, `finding severity-${finding.severity.toLowerCase()}`);
  article.id = `finding-${finding.identifier}`;
  article.tabIndex = -1;
  article.dataset.severity = finding.severity;
  article.dataset.platform = finding.platform_key ?? GENERAL;
  const badges = element("ul", null, "badges");
  for (const text of [
    finding.status,
    `Severity: ${finding.severity}`,
    `Confidence: ${finding.confidence}`,
    finding.category,
  ]) {
    badges.append(element("li", text));
  }
  article.append(element("h3", finding.title), badges);
  if (finding.observed) {
    article.append(element("p", finding.observed));
  }

  const details = element("details");
  details.open = finding.status === "Potential issue";
  const list = element("dl");
  for (const [term, text] of [
    ["Business impact", finding.business_impact],
    ["How to check", finding.validation_requirements],
    ["Recommendation", finding.remediation],
    ["How it was detected", finding.detection_method],
    ["Limitations", finding.limitations],
    ["Evidence", evidenceText(report, finding.evidence)],
    ["Reference code", finding.identifier],
  ]) {
    list.append(element("dt", term), element("dd", text));
  }
  details.append(element("summary", "Evidence and detail"), list);
  article.append(details);
  return article;
}

// Filtered cards are hidden, not removed, so that printing can still include them all.
function applyFilters() {
  const severity = document.getElementById("severity-filter").value;
  const platform = document.getElementById("platform-filter").value;
  let shown = 0;
  for (const card of document.querySelectorAll("#findings article")) {
    card.hidden =
      (severity !== "" && card.dataset.severity !== severity) ||
      (platform !== "" && card.dataset.platform !== platform);
    shown += card.hidden ? 0 : 1;
  }
  setText("finding-count", `Showing ${shown} of ${currentReport.findings.length} findings.`);
}

function clearFilters() {
  document.getElementById("severity-filter").value = "";
  document.getElementById("platform-filter").value = "";
  applyFilters();
}

export function revealFinding(identifier) {
  clearFilters();
  const card = document.getElementById(`finding-${identifier}`);
  card.querySelector("details").open = true;
  card.scrollIntoView();
  card.focus({ preventScroll: true });
}

export function setUpFilters() {
  document.getElementById("severity-filter").addEventListener("change", applyFilters);
  document.getElementById("platform-filter").addEventListener("change", applyFilters);
}

export function renderFindings(report) {
  currentReport = report;
  const names = new Map(report.inventory.map((row) => [row.platform_key, row.platform]));
  names.set(GENERAL, "Consent and general");
  const present = new Set(report.findings.map((finding) => finding.platform_key ?? GENERAL));
  const levels = SEVERITIES.filter((level) => report.findings.some((finding) => finding.severity === level));

  replaceContent("severity-filter", option("", "All severities"), ...levels.map((level) => option(level, level)));
  replaceContent(
    "platform-filter",
    option("", "All platforms"),
    ...[...present].map((key) => option(key, names.get(key) ?? key)),
  );
  const cards = report.findings.map((finding) => findingCard(report, finding));
  if (!cards.length) {
    cards.push(element("p", "No findings were recorded.", "panel"));
  }
  replaceContent("findings", ...cards);
  // A new scenario starts unfiltered.
  clearFilters();
}
