// Scenario picker and the "Run Demo Audit" replay of precomputed results.
import { renderAdvisory } from "./advisory.js";
import { element, replaceContent, setText } from "./dom.js";
import { renderEvidence } from "./evidence.js";
import { renderFindings, setUpFilters } from "./findings.js";
import { renderConsent, renderInventory, renderOverview } from "./overview.js";
import { setUpPrinting } from "./print.js";

// These describe what the engine did when the site was built.
const REPLAY_STEPS = [
  "Replaying a precomputed result from synthetic data. Nothing is being scanned.",
  "At build time: the synthetic record went through the personal-data cleaning step.",
  "At build time: requests were matched against vendor patterns.",
  "At build time: fixed rules produced the findings.",
];
const STEP_MILLISECONDS = 350;

let selected = null;

async function loadJson(path) {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`Could not load ${path}`);
  }
  return response.json();
}

function pause(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

async function replaySteps() {
  const list = document.getElementById("replay");
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  list.replaceChildren();
  list.hidden = false;
  for (const step of REPLAY_STEPS) {
    list.append(element("li", step));
    if (!reduceMotion) {
      await pause(STEP_MILLISECONDS);
    }
  }
}

async function showResult(scenario, replay) {
  const [report, advisory] = await Promise.all([loadJson(scenario.json), loadJson(scenario.advisory), replay]);
  renderOverview(report, scenario, advisory);
  renderAdvisory(advisory, report);
  renderInventory(report);
  renderFindings(report);
  renderConsent(report);
  renderEvidence(report);
  document.getElementById("open-report").href = scenario.html;
  document.getElementById("download-report").href = scenario.html;
  document.getElementById("download-json").href = scenario.json;
  document.getElementById("report").hidden = false;
  setText("status", `Showing the precomputed result for: ${scenario.name}.`);
}

async function runDemo() {
  const scenario = selected;
  const button = document.getElementById("run");
  const choices = document.querySelectorAll("input[name=scenario]");
  // Locked while replaying, so the result always matches the chosen site.
  button.disabled = true;
  choices.forEach((choice) => (choice.disabled = true));
  document.getElementById("report").hidden = true;
  setText("status", "Replaying the precomputed result.");
  try {
    await showResult(scenario, replaySteps());
    document.getElementById("summary-title").focus();
  } catch {
    setText("status", "The sample report could not be loaded. Please reload the page.");
  }
  button.disabled = false;
  choices.forEach((choice) => (choice.disabled = false));
}

function choose(scenario) {
  selected = scenario;
  // A result left on screen would belong to the previously chosen site.
  document.getElementById("report").hidden = true;
  document.getElementById("replay").hidden = true;
  setText("status", `Selected: ${scenario.name}. Press Run Demo Audit.`);
}

function scenarioChoice(scenario, isFirst) {
  const label = element("label", null, "scenario");
  const radio = element("input");
  radio.type = "radio";
  radio.name = "scenario";
  radio.value = scenario.id;
  radio.checked = isFirst;
  radio.addEventListener("change", () => choose(scenario));
  label.append(radio, element("span", scenario.name));
  return label;
}

async function start() {
  try {
    const scenarios = await loadJson("data/index.json");
    setUpFilters();
    setUpPrinting();
    replaceContent("scenario-picker", ...scenarios.map((scenario, i) => scenarioChoice(scenario, i === 0)));
    selected = scenarios[0];
    const button = document.getElementById("run");
    button.addEventListener("click", runDemo);
    await showResult(selected);
    button.disabled = false;
    // A link to a section can only be followed once the section exists.
    if (location.hash) {
      document.getElementById(location.hash.slice(1))?.scrollIntoView();
    }
  } catch {
    setText("status", "The demo could not be loaded. Please reload the page.");
  }
}

start();
