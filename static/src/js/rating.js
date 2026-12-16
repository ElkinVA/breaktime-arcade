// Rating vote widget on the public game detail page (§2.9).
// Progressive enhancement: the form posts JSON to the existing ratings API.
function setStatus(node, message, state) {
  if (!node) {
    return;
  }
  node.textContent = message;
  node.dataset.state = state;
}

function errorMessage(form, code) {
  if (code === "E_PLAYTIME_REQUIRED") {
    return form.dataset.playtimeMessage || form.dataset.errorMessage;
  }
  if (code === "E_RATE_LIMIT") {
    return form.dataset.limitMessage || form.dataset.errorMessage;
  }
  return form.dataset.errorMessage;
}

async function parseJson(response) {
  try {
    return await response.json();
  } catch {
    return {};
  }
}

function initRatingForm(form) {
  const status = form.querySelector("[data-testid='rating-vote-status']");
  const token = form.querySelector("input[name='csrfmiddlewaretoken']");
  const submit = form.querySelector("button[type='submit']");

  const choices = form.querySelector("fieldset");
  let pending = false;

  function setPending(value) {
    pending = value;
    if (submit) submit.disabled = value;
    if (choices) choices.disabled = value;
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (pending || !form.reportValidity()) {
      return;
    }
    const selected = form.querySelector("input[name='value']:checked");
    if (!selected) {
      setStatus(status, form.dataset.errorMessage, "error");
      return;
    }

    const value = Number(selected.value);
    const controller = new AbortController();
    const timeout = globalThis.setTimeout(() => controller.abort(), 12000);
    setPending(true);
    form.setAttribute("aria-busy", "true");
    setStatus(status, "", "pending");
    let confirmed = false;
    try {
      const response = await fetch(form.action, {
        method: "POST",
        credentials: "same-origin",
        redirect: "error",
        signal: controller.signal,
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": token ? token.value : "",
        },
        body: JSON.stringify({ value }),
      });
      const payload = await parseJson(response);
      if (!response.ok) {
        setStatus(status, errorMessage(form, payload?.code), "error");
        return;
      }
      // A truncated response cannot tell us whether the vote was committed.
      // Let the player retry the same value without automatically posting again.
      if (payload?.my_vote !== value) {
        setStatus(status, form.dataset.errorMessage, "error");
        return;
      }
      confirmed = true;
      setStatus(status, form.dataset.successMessage, "success");
      // Refresh the localized counts and keep the form locked until navigation.
      globalThis.setTimeout(() => {
        setPending(false);
        globalThis.location.reload();
      }, 500);
    } catch {
      setStatus(status, form.dataset.errorMessage, "error");
    } finally {
      globalThis.clearTimeout(timeout);
      form.removeAttribute("aria-busy");
      if (!confirmed) setPending(false);
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-rating-form]").forEach(initRatingForm);
});
