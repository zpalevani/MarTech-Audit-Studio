// Action plan, business impact and advisory opportunities, each linked to findings.
import { element, replaceContent, setText } from "./dom.js";
import { revealFinding } from "./findings.js";

function findingLink(identifier, text) {
  const link = element("a", text);
  link.href = `#finding-${identifier}`;
  link.addEventListener("click", (event) => {
    event.preventDefault();
    revealFinding(identifier);
  });
  return link;
}

function linksTo(report, identifiers) {
  const paragraph = element("p", "Based on: ", "meta");
  identifiers.forEach((identifier, index) => {
    const finding = report.findings.find((item) => item.identifier === identifier);
    if (index) {
      paragraph.append("; ");
    }
    paragraph.append(findingLink(identifier, finding.title));
  });
  return paragraph;
}

function showStatement(id, text) {
  setText(id, text);
  document.getElementById(id).hidden = !text;
}

function actionItem(action) {
  const item = element("li");
  item.append(element("span", action.priority, "priority"), element("h3", action.title));
  item.append(element("p", action.step));
  if (action.then) {
    item.append(element("p", action.then));
  }
  const links = element("p", null, "meta");
  action.findings.forEach((identifier, index) => {
    if (index) {
      links.append(" ");
    }
    const label = action.findings.length > 1 ? `View finding ${index + 1}` : "View finding";
    links.append(findingLink(identifier, label));
  });
  item.append(links);
  return item;
}

// The Overview's shortlist: what to check, linked straight to the finding.
function priorityItem(action) {
  const item = element("li");
  item.append(element("span", action.priority, "priority"), findingLink(action.findings[0], action.title));
  return item;
}

function impactItem(report, impact) {
  const item = element("li");
  const list = element("dl");
  for (const { area, text } of impact.areas) {
    list.append(element("dt", area), element("dd", text));
  }
  item.append(element("h3", impact.title), element("p", impact.condition), list);
  item.append(linksTo(report, [impact.finding]));
  return item;
}

function opportunityItem(report, opportunity) {
  const item = element("li");
  item.append(
    element("h3", opportunity.title),
    element("p", opportunity.text),
  );
  const details = element("details");
  details.append(element("summary", "Which findings suggest this"), linksTo(report, opportunity.findings));
  item.append(details);
  return item;
}

export function renderAdvisory(advisory, report) {
  showStatement("action-statement", advisory.actions.statement);
  replaceContent("action-plan", ...advisory.actions.items.map(actionItem));
  replaceContent("priority", ...advisory.actions.items.map(priorityItem));
  showStatement("impact-statement", advisory.impacts.statement);
  replaceContent("impacts", ...advisory.impacts.items.map((impact) => impactItem(report, impact)));
  replaceContent("opportunities", ...advisory.opportunities.map((item) => opportunityItem(report, item)));
}
