// Restore appearance before the first paint. A blocked store still allows per-page choices.
(() => {
  const key = "layouttk.docs.appearance";
  const root = document.documentElement;
  let choice = "system";
  try {
    const stored = localStorage.getItem(key);
    if (stored === "light" || stored === "dark") choice = stored;
  } catch {}
  const apply = () => {
    root.style.colorScheme = choice === "system" ? "light dark" : choice;
    for (const source of document.querySelectorAll(".layouttk-home source")) {
      source.media = choice === "system" ? "(prefers-color-scheme: dark)" :
        choice === "dark" ? "all" : "not all";
    }
  };
  apply();
  document.addEventListener("DOMContentLoaded", () => {
    const controls = document.querySelector(".appearance");
    if (controls) {
      apply();
      controls.querySelector('input[value="' + choice + '"]').checked = true;
      controls.hidden = false;
      controls.addEventListener("change", event => {
        choice = event.target.value;
        apply();
        try { localStorage.setItem(key, choice); } catch {}
      });
    }

    const search = document.querySelector('#rtd-search-form input[name="q"]');
    if (!search) return;
    const nav = document.querySelector(".wy-nav-side");
    const menu = document.querySelector('[data-toggle="wy-nav-top"]');
    const focusSearch = () => {
      if (menu.offsetWidth && !nav.classList.contains("shift")) menu.click();
      search.focus();
      search.select();
    };
    document.querySelector(".mobile-search").addEventListener("click", focusSearch);
    document.addEventListener("keydown", event => {
      if (event.defaultPrevented || event.metaKey || event.altKey || event.ctrlKey) return;
      if (event.key === "Escape" && nav.classList.contains("shift")) {
        menu.click();
        menu.focus();
      } else if (event.key === "/" && !event.target.isContentEditable &&
                 !event.target.matches("input, textarea, select")) {
        event.preventDefault();
        focusSearch();
      }
    });
  });
})();
