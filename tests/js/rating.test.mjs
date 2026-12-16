import assert from "node:assert/strict";
import test from "node:test";

async function setup(t, respond) {
  const button = {}, fieldset = {}, status = { dataset: {} };
  const selected = { value: "4" };
  const fields = {
    "[data-testid='rating-vote-status']": status,
    "input[name='csrfmiddlewaretoken']": { value: "token" },
    "button[type='submit']": button,
    "input[name='value']:checked": selected,
    fieldset,
  };
  let submit;
  const form = {
    action: "/api/v1/games/game/rating",
    dataset: { successMessage: "saved", errorMessage: "error", limitMessage: "limit", playtimeMessage: "play" },
    querySelector: key => fields[key],
    reportValidity: () => true,
    addEventListener(name, fn) { if (name === "submit") submit = fn; },
    setAttribute(name, value) { this[name] = value; },
    removeAttribute(name) { delete this[name]; },
  };
  const reload = t.mock.fn();
  globalThis.location = { reload };
  globalThis.document = {
    querySelectorAll: () => [form],
    addEventListener(name, fn) { if (name === "DOMContentLoaded") fn(); },
  };
  t.after(() => { delete globalThis.location; delete globalThis.document; });
  const network = t.mock.method(globalThis, "fetch", respond);
  t.mock.timers.enable({ apis: ["setTimeout"] });
  await import("../../static/src/js/rating.js?" + crypto.randomUUID());
  return { send: () => submit({ preventDefault() {} }), network, form, button, fieldset, status, reload };
}

test("unconfirmed votes leave the selection available and never reload", async t => {
  const replies = [
    new Response('{"my_vote":'),
    new Response("<html>sign in</html>"),
    new Response(null, { status: 204 }),
    Response.json(null),
    Response.json({ my_vote: 1 }),
    Response.json({ my_vote: "4" }),
    Response.json({ code: "E_RATE_LIMIT" }, { status: 429 }),
    Response.json({ code: "E_PLAYTIME_REQUIRED" }, { status: 403 }),
  ];
  const ui = await setup(t, async () => replies.shift());
  for (const message of ["error", "error", "error", "error", "error", "error", "limit", "play"]) {
    await ui.send();
    assert.equal(ui.status.textContent, message);
    assert.equal(ui.status.dataset.state, "error");
    assert.equal(ui.form["aria-busy"], undefined);
    assert.equal(ui.button.disabled, false);
    assert.equal(ui.fieldset.disabled, false);
    t.mock.timers.tick(60000);
    assert.equal(ui.reload.mock.callCount(), 0);
  }
});

test("only one submission until a matching confirmation reloads the card", async t => {
  const ui = await setup(t, async () => Response.json({ my_vote: 4 }));
  const first = ui.send();
  assert.equal(ui.form["aria-busy"], "true");
  assert.equal(ui.fieldset.disabled, true);
  await ui.send();
  await first;
  assert.equal(ui.status.textContent, "saved");
  assert.equal(ui.status.dataset.state, "success");
  assert.equal(ui.button.disabled, true);
  await ui.send();
  assert.equal(ui.network.mock.callCount(), 1);
  const [url, options] = ui.network.mock.calls[0].arguments;
  assert.equal(url, ui.form.action);
  assert.equal(options.headers["X-CSRFToken"], "token");
  assert.deepEqual(JSON.parse(options.body), { value: 4 });
  t.mock.timers.tick(500);
  assert.equal(ui.reload.mock.callCount(), 1);
});

test("a stalled request is aborted and a deliberate retry can succeed", async t => {
  const ui = await setup(t, async (_, { signal }) => new Promise((resolve, reject) => {
    signal.addEventListener("abort", () => reject(signal.reason));
  }));
  const pending = ui.send();
  t.mock.timers.tick(30000);
  await pending;
  assert.equal(ui.status.textContent, "error");
  assert.equal(ui.fieldset.disabled, false);
  assert.equal(ui.button.disabled, false);
  assert.equal(ui.network.mock.callCount(), 1);
  ui.network.mock.mockImplementation(async () => Response.json({ my_vote: 4 }));
  await ui.send();
  assert.equal(ui.status.textContent, "saved");
  t.mock.timers.tick(500);
  assert.equal(ui.reload.mock.callCount(), 1);
});
