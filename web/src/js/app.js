// Scenario picker and the "Analyze Demo Site" replay of precomputed results.
import { element, replaceContent, setText } from "./dom.js";
import { setUpFilters } from "./findings.js";
import { setUpLive } from "./live.js";
import { setUpPrinting } from "./print.js";
import { renderReport } from "./render.js";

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
  renderReport(report, scenario, advisory);
  document.getElementById("open-report").href = scenario.html;
  document.getElementById("download-report").href = scenario.html;
  document.getElementById("download-json").href = scenario.json;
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
  setText("status", `Selected: ${scenario.name}. Press Analyze Demo Site.`);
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
  // The local application marks its page; the public website has no backend.
  if (document.querySelector("meta[name=audit-api]")) {
    setUpFilters();
    setUpPrinting();
    setUpLive();
    return;
  }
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
