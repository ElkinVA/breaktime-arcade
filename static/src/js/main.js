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

// Only the results are cached. The header and filters keep their listeners.
// Keep the debounce timer cancellable before HTMX has created an XHR.
// Otherwise a pending search can push a new entry after Back, losing Forward.
let searchTimer;
function cancelCatalogSearch() {
  clearTimeout(searchTimer);
  searchTimer = undefined;
}

function scheduleCatalogSearch(event) {
  const search = event.target;
  if (search.id !== "catalog-search" || !search.form) return;
  cancelCatalogSearch();
  if (event.isComposing) return;
  searchTimer = setTimeout(() => {
    searchTimer = undefined;
    if (search.isConnected && search.form) {
      search.form.dispatchEvent(new Event("catalog-search", { bubbles: true }));
    }
  }, 400);
}

// Chromium can deliver the final input while isComposing is still true.
// Browsers firing input afterwards simply replace the same timer.
document.addEventListener("compositionend", scheduleCatalogSearch);
document.addEventListener("input", scheduleCatalogSearch);

window.addEventListener("popstate", cancelCatalogSearch, true);
window.addEventListener("pagehide", cancelCatalogSearch);
document.addEventListener("htmx:historyRestore", cancelCatalogSearch);

let catalogRequest;
let retrySource;
document.addEventListener("htmx:beforeRequest", ({ detail }) => {
  if (detail.target?.id !== "game-results") return;
  cancelCatalogSearch();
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

function restoreCatalogFilters(form) {
  // The live controls already describe the next query when HTMX snapshots
  // the previous results. Restore them from the history entry instead.
  const query = new URLSearchParams(location.search);
  for (const control of form.elements) {
    if (!control.name) continue;
    const values = query.getAll(control.name);
    const value = values.at(-1) ?? "";
    if (control.type === "checkbox") {
      control.checked = control.name === "mobile"
        ? ["1", "true", "on", "yes"].includes(value.toLowerCase())
        : values.includes(control.value);
    } else if (control.tagName === "SELECT") {
      control.value = control.name === "language" ? value.trim().toLowerCase() : value;
      if (control.selectedIndex < 0) control.selectedIndex = 0;
    } else if (control.name === "q") {
      control.value = value.trim().slice(0, 80);
    }
  }
}

document.addEventListener("htmx:historyRestore", () => {
  const form = document.querySelector("[data-testid='catalog-filters']");
  if (!form) return;
  restoreCatalogFilters(form);
  const pending = catalogRequest;
  catalogRequest = null;
  pending?.abort();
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
