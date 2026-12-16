import assert from "node:assert/strict";
import test from "node:test";
import { setImmediate as tick } from "node:timers/promises";

async function launch(t, activate, close = () => new Response(null, { status: 204 })) {
    const origin = "https://game.test";
    const listeners = new Map();
    const messages = [];
    const frame = {
        dataset: { gameId: "game", src: origin + "/v/hash/index.html", csrf: "csrf", startError: "Retry" },
        contentWindow: { postMessage: message => messages.push(message) },
    };
    const status = { hidden: true };
    globalThis.document = {
        getElementById: id => id === "game-frame" ? frame : id === "player-status" ? status : null,
        addEventListener() {},
        querySelector: () => null,
    };
    globalThis.window = {
        addEventListener: (name, fn) => listeners.set(name, fn),
        removeEventListener: name => listeners.delete(name),
    };
    const ids = [], closes = [], activations = [];
    t.mock.method(globalThis, "setInterval", () => 0);
    const timeout = globalThis.setTimeout;
    t.mock.method(globalThis, "setTimeout", (fn, ms, ...args) => ms === 20000 ? 0 : timeout(fn, ms, ...args));
    t.mock.method(globalThis, "fetch", async (url, opts) => {
        if (url.endsWith("/sessions")) {
            const sessionId = crypto.randomUUID();
            ids.push(sessionId);
            return Response.json({ sessionId, ticket: "ticket" });
        }
        if (url.endsWith("/activate")) {
            activations.push(url);
            return activate(ids.at(-1), ids.length);
        }
        if (!url.endsWith("/close")) throw new Error("Unexpected request");
        closes.push({ url, keepalive: opts.keepalive, csrf: opts.headers["X-CSRFToken"] });
        return close(closes.length);
    });
    await import("../../static/src/js/player.js?" + crypto.randomUUID());
    await tick();
    const send = async type => {
        listeners.get("message")({
            source: frame.contentWindow, origin,
            data: { type, source: "ba-sdk", protocol: 1, requestId: crypto.randomUUID(), sessionId: ids[0], payload: {} },
        });
        await tick();
    };
    return { status, frame, ids, closes, activations, messages, send, hide: () => listeners.get("pagehide")() };
}

const url = id => "/api/v1/sessions/" + id + "/close";
for (const [failure, reply] of [
    ["lost reply", () => { throw new TypeError("disconnected"); }],
    ["cut JSON", () => new Response('{"context":')],
    ["empty response", () => new Response(null, { status: 204 })],
    ["mismatched context", () => Response.json({ context: { sessionId: crypto.randomUUID() } })],
    ["gateway error", () => new Response(null, { status: 503 })],
]) {
    test("abandon only the issued ticket after " + failure, async t => {
        const p = await launch(t, reply);
        assert.equal(p.status.hidden, false);
        assert.equal(p.status.textContent, "Retry");
        assert.equal(p.frame.src, undefined);
        assert.equal(p.activations.length, 1);
        assert.deepEqual(p.closes, [{ url: url(p.ids[0]), keepalive: true, csrf: "csrf" }]);
        p.hide();
        assert.equal(p.closes.length, 1);
    });
}

test("a known rejection does not consume close quota", async t => {
    const p = await launch(t, () => Response.json({ message: "Too many sessions" }, { status: 429 }));
    assert.equal(p.status.hidden, false);
    assert.equal(p.status.textContent, "Too many sessions");
    p.hide();
    assert.equal(p.closes.length, 0);
});

test("pagehide closes the issued session while activation is pending", async t => {
    const gate = Promise.withResolvers();
    const p = await launch(t, () => gate.promise);
    assert.equal(p.closes.length, 0);
    p.hide();
    await tick();
    assert.equal(p.closes[0]?.url, url(p.ids[0]));
    gate.resolve(Response.json({ context: { sessionId: p.ids[0] } }));
    await tick();
    assert.equal(p.frame.src, undefined);
    assert.equal(p.closes.length, 1);
});

test("pagehide retries a lost activation cleanup after a failed close", async t => {
    const p = await launch(t, () => new Response("{"), n => new Response(null, { status: n === 1 ? 503 : 204 }));
    p.hide();
    await tick();
    p.hide();
    assert.deepEqual(p.closes.map(c => c.url), [url(p.ids[0]), url(p.ids[0])]);
});

test("failed replay cleans up its own ticket and a later replay can start", async t => {
    const p = await launch(t, (sessionId, n) => n === 2 ? new Response("{") : Response.json({ context: { sessionId } }));
    await p.send("ba:hello");
    await p.send("ba:newSession");
    assert.equal(p.messages.at(-1).type, "ba:error");
    assert.deepEqual(p.closes.map(c => c.url), p.ids.map(url));
    await p.send("ba:newSession");
    assert.equal(p.ids.length, 3);
    assert.equal(p.messages.at(-1).type, "ba:session");
    assert.equal(p.activations.length, 3);
    p.hide();
    assert.deepEqual(p.closes.map(c => c.url), p.ids.map(url));
});

test("late cleanup of one replay leaves the next pending ticket alone", async t => {
    const oldClose = Promise.withResolvers();
    const nextActivation = Promise.withResolvers();
    const p = await launch(t, (sessionId, n) => {
        if (n === 1) return Response.json({ context: { sessionId } });
        if (n === 2) throw new TypeError("disconnected");
        return nextActivation.promise;
    }, n => n === 2 ? oldClose.promise : new Response(null, { status: 204 }));
    await p.send("ba:hello");
    await p.send("ba:newSession");
    await p.send("ba:newSession");
    assert.equal(p.ids.length, 3);
    oldClose.resolve(new Response(null, { status: 204 }));
    await tick();
    p.hide();
    assert.deepEqual(p.closes.map(c => c.url), p.ids.map(url));
    nextActivation.resolve(Response.json({ context: { sessionId: p.ids[2] } }));
    await tick();
    assert.equal(p.messages.at(-1).type, "ba:error");
});
