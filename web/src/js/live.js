// Analyze a real website. Only used when the local application serves the page.
import { element, replaceContent, setText } from "./dom.js";
import { renderReport } from "./render.js";

const LIVE_STEPS = [
  "The page was opened once in a locked-down browser. Nothing was clicked or typed.",
  "Recognized tracking requests were blocked. Files loaded from other sites can still carry data to them.",
  "Values recognized as identifying a person were removed or replaced before analysis. Host names are kept.",
  "Fixed rules produced the inventory and findings. No AI model produces a report.",
  "The action plan, impacts and discussion topics were derived from those findings.",
];
const downloads = [];

// The key arrives in the part of the address that is never sent to a server.
function readKey() {
  const match = location.hash.match(/^#key=([\w-]+)$/);
  if (match) {
    sessionStorage.setItem("audit-key", match[1]);
    history.replaceState(null, "", location.pathname);
  }
  return sessionStorage.getItem("audit-key");
}

function offerDownload(id, text, type, fileName) {
  const link = document.getElementById(id);
  const address = URL.createObjectURL(new Blob([text], { type }));
  downloads.push(address);
  link.href = address;
  link.download = fileName;
}

function show(result) {
  const { report, advisory, html } = result;
  // Not new URL(): a cleaned host such as "[removed].example.com" would make it throw.
  const host = report.run.final_url.split("/")[2];
  renderReport(report, { description: `Analysis of ${host}, ${report.run.scan_time_text}.` }, advisory);
  renderHosts(report.third_party_hosts);
  downloads.splice(0).forEach((address) => URL.revokeObjectURL(address));
  const fileName = `analysis-${host.replace(/[^a-z0-9.-]/g, "")}`;
  offerDownload("download-report", html, "text/html", `${fileName}.html`);
  offerDownload("download-json", JSON.stringify(report, null, 2), "application/json", `${fileName}.json`);
}

function renderHosts(hosts) {
  const rows = hosts.map((item) => {
    const line = element("tr");
    const name = element("th", item.host);
    name.scope = "row";
    line.append(name, element("td", item.loaded), element("td", item.blocked), element("td", item.failed));
    return line;
  });
  replaceContent("hosts", ...rows);
  document.getElementById("hosts-block").hidden = false;
}

async function run(event) {
  event.preventDefault();
  const button = document.getElementById("run-live");
  const typed = document.getElementById("access-key").value;
  if (typed) {
    sessionStorage.setItem("audit-key", typed);
  }
  button.disabled = true;
  document.getElementById("report").hidden = true;
  setText("status", "Analyzing. This can take up to two minutes.");
  try {
    const response = await fetch("api/audit", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${sessionStorage.getItem("audit-key") ?? ""}`,
      },
      body: JSON.stringify({
        url: document.getElementById("url").value,
      }),
    });
    const result = await response.json();
    if (!response.ok) {
      document.getElementById("key-field").hidden = response.status !== 401;
      setText("status", result.message);
    } else {
      show(result);
      setText("status", "Analysis finished.");
      document.getElementById("summary-title").focus();
    }
  } catch {
    setText("status", "The analysis could not be run. Check that the application is still running.");
  }
  button.disabled = false;
}

export function setUpLive() {
  const form = document.getElementById("live-form");
  document.documentElement.dataset.mode = "live"; // picks the printed page header
  document.getElementById("demo-controls").hidden = true;
  document.getElementById("open-report").hidden = true;
  setText("mode-tag", "Local application");
  replaceContent("how-steps", ...LIVE_STEPS.map((step) => element("li", step)));
  document.getElementById("key-field").hidden = Boolean(readKey());
  form.addEventListener("submit", run);
  form.hidden = false;
}
