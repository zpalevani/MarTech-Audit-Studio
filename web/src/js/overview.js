// Scan status, summary cards, tag inventory and consent signals.
import { element, evidenceText, listItems, replaceContent, setText } from "./dom.js";

const BANNER_STATUS = {
  cmpuishown: "Consent banner shown",
  tcloaded: "Stored consent choice loaded",
  useractioncomplete: "Visitor made a choice",
};

function metric({ value, label }) {
  const item = element("li");
  item.append(element("span", String(value), "metric-value"), element("span", label, "metric-label"));
  return item;
}

export function renderOverview(report, scenario, advisory) {
  const coverage = report.coverage;
  const reasons = coverage.reason_descriptions.join("; ");
  const status = coverage.scan_status[0].toUpperCase() + coverage.scan_status.slice(1);
  setText("data-notice", report.data_notice);
  setText("scenario-description", scenario.description);
  setText("scan-status", `Scan status: ${status}${reasons ? ` because ${reasons}` : ""}.`);
  listItems("key-limitations", coverage.key_limitations);

  setText("headline", report.summary.headline);
  replaceContent("metrics", ...advisory.metrics.map(metric));
}

function inventoryRow(report, row) {
  const platform = element("th", row.platform);
  platform.scope = "row";
  const state = element("td", row.state);
  state.append(element("span", row.coverage, "meta detail"));
  const line = element("tr");
  line.append(
    platform,
    state,
    element("td", row.public_id ?? "not visible"),
    element("td", row.events.join(", ") || "none seen"),
    element("td", row.evidence.length ? evidenceText(report, row.evidence) : "none", "meta"),
  );
  return line;
}

export function renderInventory(report) {
  replaceContent("inventory", ...report.inventory.map((row) => inventoryRow(report, row)));
}

function consentCode(consent, name) {
  const values = consent[name];
  if (values === null) {
    return "Not checked";
  }
  if (consent.not_recorded.includes(name)) {
    return values.length ? `${values.join(", ")}; also seen, not recorded` : "seen, not recorded";
  }
  return values.join(", ") || "none seen";
}

function consentCommands(consent) {
  if (consent.gtag_commands === null) {
    return ["Google consent commands: Not checked"];
  }
  if (!consent.gtag_commands.length) {
    return ["Google consent commands: none seen"];
  }
  return consent.gtag_commands.map((item) => {
    const values = Object.entries(item.values).map(([name, value]) => `${name} ${value}`);
    return `Google consent command "${item.command}": ${values.join(", ")}`;
  });
}

function consentInterface(tcf) {
  const label = "IAB TCF consent interface (an industry standard for consent banners)";
  if (tcf === null) {
    return [`${label}: Not checked`];
  }
  if (!tcf.present) {
    return [`${label}: No`];
  }
  const applies = tcf.gdpr_applies === null ? "Not stated" : tcf.gdpr_applies ? "Yes" : "No";
  return [
    `${label}: Yes`,
    `Interface says GDPR applies: ${applies}`,
    `Banner status: ${BANNER_STATUS[tcf.event_status] ?? "Not stated"}`,
  ];
}

export function renderConsent(report) {
  const consent = report.consent;
  listItems("consent", [
    ...consentCommands(consent),
    `Google consent code gcs, as sent: ${consentCode(consent, "gcs")}`,
    `Google consent code gcd, as sent: ${consentCode(consent, "gcd")}`,
    ...consentInterface(consent.tcf),
  ]);
}
