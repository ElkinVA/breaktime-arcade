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

// HTMX can restore the entire catalog from history. Resolve elements at
// event time so a restored page does not keep references to the old form.
let catalogRequest;
let retrySource;
document.addEventListener("htmx:beforeRequest", ({ detail }) => {
  if (detail.target?.id !== "game-results") return;
  catalogRequest = detail.xhr;
  retrySource = null;
  document.getElementById("catalog-error").hidden = true;
  detail.target.setAttribute("aria-busy", "true");
});

document.addEventListener("htmx:afterRequest", ({ detail }) => {
  if (detail.xhr !== catalogRequest || detail.target?.id !== "game-results") return;
  detail.target.removeAttribute("aria-busy");
});

function catalogFailed({ detail }) {
  if (detail.xhr !== catalogRequest || detail.target?.id !== "game-results") return;
  retrySource = detail.elt;
  document.getElementById("catalog-error").hidden = false;
}

for (const event of ["htmx:sendError", "htmx:timeout", "htmx:responseError"]) {
  document.addEventListener(event, catalogFailed);
}

document.addEventListener("click", (event) => {
  if (!event.target.closest("#catalog-retry") || !retrySource?.isConnected) return;
  const source = retrySource;
  if (source.matches("form")) source.requestSubmit();
  else source.click();
});

document.addEventListener("htmx:historyRestore", () => {
  catalogRequest = null;
  retrySource = null;
  const error = document.getElementById("catalog-error");
  if (error) error.hidden = true;
  document.getElementById("game-results")?.removeAttribute("aria-busy");
});

// Carry filters only on explicit return links, without persisting searches
// or changing the canonical game URL. A missing referrer leaves the link intact.
function restoreCatalogLink() {
  const link = document.querySelector("[data-catalog-return]");
  if (!link || link.search || !document.referrer) return;
  const previous = new URL(document.referrer);
  if (previous.origin !== location.origin || previous.pathname !== link.pathname) return;
  const filters = new URLSearchParams();
  const allowed = new Set(["q", "genre", "language", "duration", "sort", "mobile", "tag", "page"]);
  for (const [key, value] of previous.searchParams) {
    if (allowed.has(key)) filters.append(key, value);
  }
  if (filters.size) link.setAttribute("href", link.pathname + "?" + filters.toString());
}

document.addEventListener("DOMContentLoaded", () => {
  restoreCatalogLink();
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
