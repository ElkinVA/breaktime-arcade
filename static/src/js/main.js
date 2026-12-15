// CSP-совместимость (§2.3): allowEval выключается до инициализации HTMX.
if (window.htmx) {
  window.htmx.config.allowEval = false;
}

const THEME_KEY = "ba_theme";

function applyTheme(value) {
  document.documentElement.dataset.theme = value;
  document.cookie = `ba_theme=${value}; path=/; max-age=31536000; SameSite=Lax`;
}

function readCookie(name) {
  const row = document.cookie.split("; ").find((item) => item.startsWith(`${name}=`));
  return row ? row.split("=")[1] : null;
}

export function csrfToken() {
  return readCookie("csrftoken") ?? "";
}

document.addEventListener("DOMContentLoaded", () => {
  // The search field can receive input before HTMX attaches its listeners.
  const search = document.getElementById("catalog-search");
  if (search && search.value !== search.defaultValue) {
    search.dispatchEvent(new Event("input", { bubbles: true }));
  }

  const picker = document.querySelector("[data-language-picker]");
  if (picker) {
    // HTMX changes the catalog query without replacing the header.
    const syncCatalogQuery = () => {
      if (!document.querySelector("[data-testid='catalog-filters']")) return;
      for (const link of picker.querySelectorAll("a[href]")) {
        link.search = window.location.search;
      }
    };
    document.addEventListener("htmx:pushedIntoHistory", syncCatalogQuery);
    document.addEventListener("htmx:historyRestore", syncCatalogQuery);
    const closeOutside = (event) => {
      if (picker.open && !picker.contains(event.target)) picker.open = false;
    };
    document.addEventListener("click", closeOutside);
    document.addEventListener("focusin", closeOutside);
    picker.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && picker.open) {
        picker.open = false;
        picker.querySelector("summary").focus();
      }
    });
  }

  const saved = readCookie("ba_theme");
  if (saved === "light" || saved === "dark") {
    document.documentElement.dataset.theme = saved;
  }
  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    button.addEventListener("click", () => {
      const selected = document.documentElement.dataset.theme;
      const dark = selected ? selected === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
      applyTheme(dark ? "light" : "dark");
    });
  });
});

export { THEME_KEY, applyTheme };
