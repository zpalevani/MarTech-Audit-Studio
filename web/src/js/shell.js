// The collapsible sidebar and the marker for the section being read.
const SIDEBAR_KEY = "sidebar";
const narrow = window.matchMedia("(max-width: 63.99rem)");

function savedState() {
  try {
    return localStorage.getItem(SIDEBAR_KEY);
  } catch {
    return null;
  }
}

function setSidebar(state, remember) {
  document.documentElement.dataset.sidebar = state;
  document.getElementById("sidebar-toggle")?.setAttribute("aria-expanded", String(state === "open"));
  // Only the desktop choice is kept: on a phone the menu always starts closed.
  if (remember && !narrow.matches) {
    try {
      localStorage.setItem(SIDEBAR_KEY, state);
    } catch {
      // Blocked storage only means the choice is not remembered.
    }
  }
}

function startingState() {
  return narrow.matches || savedState() === "closed" ? "closed" : "open";
}

setSidebar(startingState(), false);
narrow.addEventListener("change", () => setSidebar(startingState(), false));

function markCurrent(link) {
  for (const other of document.querySelectorAll("#sidebar a")) {
    other.removeAttribute("aria-current");
  }
  link.setAttribute("aria-current", "page");
}

// On the audit page the sidebar follows the reader from section to section.
function followSections() {
  const links = [...document.querySelectorAll('#sidebar a[href^="#"]')];
  if (!links.length) {
    return;
  }
  // A clicked section near the bottom cannot reach the top, so the click wins for a moment.
  let clickedAt = 0;
  window.addEventListener("scroll", () => {
    if (Date.now() - clickedAt < 900) {
      return;
    }
    const passed = links.filter((link) => {
      const section = document.getElementById(link.hash.slice(1));
      return section?.offsetParent && section.getBoundingClientRect().top < 140;
    });
    markCurrent(passed.at(-1) ?? links[0]);
  }, { passive: true });
  for (const link of links) {
    link.addEventListener("click", () => {
      clickedAt = Date.now();
      markCurrent(link);
    });
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const button = document.getElementById("sidebar-toggle");
  const sidebar = document.getElementById("sidebar");
  button.hidden = false;
  button.setAttribute("aria-label", "Menu");
  setSidebar(document.documentElement.dataset.sidebar, false);
  button.addEventListener("click", () => {
    setSidebar(document.documentElement.dataset.sidebar === "open" ? "closed" : "open", true);
  });
  sidebar.addEventListener("click", (event) => {
    if (narrow.matches && event.target.closest("a")) {
      setSidebar("closed", false);
    }
  });
  followSections();
});
