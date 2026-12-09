const progress = document.querySelector(".progress span");
const updateProgress = () => {
  if (!progress) return;
  const available = document.documentElement.scrollHeight - window.innerHeight;
  progress.style.transform = `scaleX(${available > 0 ? window.scrollY / available : 0})`;
};
window.addEventListener("scroll", updateProgress, { passive: true });
updateProgress();

const reveals = document.querySelectorAll(".reveal");
if ("IntersectionObserver" in window && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        entry.target.classList.add("visible");
        observer.unobserve(entry.target);
      }
    });
  }, { rootMargin: "0px 0px -8%", threshold: 0.08 });
  reveals.forEach((item) => {
    observer.observe(item);
    item.classList.add("reveal-ready");
  });
}

const menuButton = document.querySelector(".menu-button");
const nav = document.querySelector("#issue-nav");
if (menuButton && nav) {
  menuButton.addEventListener("click", () => {
    const open = nav.classList.toggle("open");
    menuButton.setAttribute("aria-expanded", String(open));
  });
  const closeMenu = () => {
    nav.classList.remove("open");
    menuButton.setAttribute("aria-expanded", "false");
  };
  nav.querySelectorAll("a").forEach((link) => link.addEventListener("click", closeMenu));
  document.addEventListener("keydown", (event) => {
    if (event.defaultPrevented || event.key !== "Escape" || !nav.classList.contains("open") || document.querySelector(".curation-library[open]")) return;
    closeMenu();
    menuButton.focus();
  });
}

const printButton = document.querySelector(".print-button");
if (printButton) {
  printButton.textContent = "Print";
  printButton.addEventListener("click", () => window.print());
}
