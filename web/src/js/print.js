// Printing: open every collapsed section first, then put the page back as it was.

export function setUpPrinting() {
  let opened = [];
  window.addEventListener("beforeprint", () => {
    opened = [...document.querySelectorAll("#report details:not([open])")];
    opened.forEach((details) => (details.open = true));
  });
  window.addEventListener("afterprint", () => {
    opened.forEach((details) => (details.open = false));
  });
  document.getElementById("print").addEventListener("click", () => window.print());
}
