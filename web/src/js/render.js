// Draw one report into the page. Used by the demo and by live audits.
import { renderAdvisory } from "./advisory.js";
import { renderEvidence } from "./evidence.js";
import { renderFindings } from "./findings.js";
import { renderConsent, renderInventory, renderOverview } from "./overview.js";

export function renderReport(report, scenario, advisory) {
  renderOverview(report, scenario, advisory);
  renderAdvisory(advisory, report);
  renderInventory(report);
  renderFindings(report);
  renderConsent(report);
  renderEvidence(report);
  document.getElementById("report").hidden = false;
}
