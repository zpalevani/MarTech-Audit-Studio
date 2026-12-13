// The expandable technical evidence: blocked requests, limitations and run details.
import { element, listItems, replaceContent, setText } from "./dom.js";

function row(cellTag, values) {
  const line = element("tr");
  line.append(...values.map((value) => element(cellTag, value)));
  return line;
}

function blockedTable(blocked) {
  if (blocked === null) {
    return element("p", "Blocked requests: not checked. The page could not be analyzed.");
  }
  if (!blocked.length) {
    return element("p", "No blocked requests were recorded.");
  }
  const wrapper = element("div", null, "table-scroll");
  wrapper.tabIndex = 0;
  const table = element("table");
  table.append(row("th", ["Request", "Method", "Host", "Path", "Type"]));
  for (const item of blocked) {
    table.append(row("td", [item.reference.slice(1), item.method, item.host, item.path, item.resource_type]));
  }
  wrapper.append(table);
  return wrapper;
}

export function renderEvidence(report) {
  replaceContent("blocked", blockedTable(report.coverage.blocked_requests));
  listItems("limitations", report.coverage.limitations);
  setText(
    "run-details",
    (report.synthetic
      ? `Fictional page: ${report.run.final_url}. Recorded scan time in the synthetic data: `
      : `Page reached: ${report.run.final_url}. Scan time: `) +
      `${report.run.scan_time_text}. Report format version ${report.schema_version}.`,
  );
}
