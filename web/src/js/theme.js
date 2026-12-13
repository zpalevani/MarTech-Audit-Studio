// Light and dark mode. Loaded in <head> without "defer", so the colours are right
// before the page is first drawn.
const THEME_KEY = "theme";
const systemDark = window.matchMedia("(prefers-color-scheme: dark)");

// Storage can be blocked by the browser; the toggle then works for this page only.
function savedTheme() {
  try {
    const value = localStorage.getItem(THEME_KEY);
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null;
  }
}

function saveTheme(theme) {
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    // Nothing to do: the choice simply will not be remembered.
  }
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const button = document.getElementById("theme-toggle");
  if (button) {
    const label = `Switch to ${theme === "dark" ? "light" : "dark"} mode`;
    button.setAttribute("aria-label", label);
    button.title = label;
  }
}

function systemTheme() {
  return systemDark.matches ? "dark" : "light";
}

applyTheme(savedTheme() ?? systemTheme());

// Until a choice is made, keep following the system.
systemDark.addEventListener("change", () => {
  if (!savedTheme()) {
    applyTheme(systemTheme());
  }
});

document.addEventListener("DOMContentLoaded", () => {
  const button = document.getElementById("theme-toggle");
  applyTheme(document.documentElement.dataset.theme);
  button.hidden = false;
  button.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    applyTheme(next);
    saveTheme(next);
  });
});

// The full report has no script of its own, so the choice travels in its link.
for (const type of ["click", "auxclick", "contextmenu"]) {
  document.addEventListener(type, (event) => {
    const link = event.target.closest?.("#open-report");
    if (link) {
      link.hash = `theme-${document.documentElement.dataset.theme}`;
    }
  }, true);
}
