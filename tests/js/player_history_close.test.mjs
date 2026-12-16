import assert from "node:assert/strict";
import test from "node:test";
import { setImmediate as tick } from "node:timers/promises";

async function launch(t, close) {
    const listeners = new Map();
    const origin = "https://game.test";
    const frame = {
        dataset: { gameId: "game", src: origin + "/v/hash/index.html", csrf: "token" },
        contentWindow: { postMessage() {} },
    };
    globalThis.document = {
        getElementById: id => id === "game-frame" ? frame : null,
        addEventListener() {},
    };
    let reloads = 0;
    globalThis.window = {
        addEventListener: (name, fn) => listeners.set(name, fn),
        removeEventListener: name => listeners.delete(name),
        location: { reload() { reloads++; } },
    };
    let sessionId;
    const calls = [];
    t.mock.method(globalThis, "setInterval", () => 0);
    t.mock.method(globalThis, "fetch", async (url, options) => {
        if (url.endsWith("/sessions")) {
            sessionId = crypto.randomUUID();
            return Response.json({ sessionId, ticket: "ticket" });
        }
        if (url.endsWith("/activate")) return Response.json({ context: { sessionId } });
        if (!url.endsWith("/close")) throw new Error("Unexpected request");
        calls.push({ url, keepalive: options.keepalive });
        return close(options);
    });
    await import("../../static/src/js/player.js?" + crypto.randomUUID());
    await tick();
    const send = type => listeners.get("message")({
        source: frame.contentWindow, origin,
        data: { type, source: "ba-sdk", protocol: 1, requestId: crypto.randomUUID(), sessionId, payload: {} },
    });
    await send("ba:hello");
    return { listeners, calls, send, session: () => sessionId, reloads: () => reloads };
}

for (const outcome of [204, 503, "offline"]) {
    test("restored player retries only unconfirmed closes: " + outcome, async t => {
        const player = await launch(t, () => {
            if (outcome === "offline") throw new Error("offline");
            return new Response(null, { status: outcome });
        });
        player.listeners.get("pagehide")({ persisted: true });
        await tick();
        player.listeners.get("pageshow")({ persisted: true });
        assert.equal(player.reloads(), 1);
        player.listeners.get("pagehide")({ persisted: false });
        assert.equal(player.calls.length, outcome === 204 ? 1 : 2);
        for (const call of player.calls) {
            assert.equal(call.url, "/api/v1/sessions/" + player.session() + "/close");
            assert.equal(call.keepalive, true);
        }
    });
}

test("a late close confirmation never marks a replacement session closed", async t => {
    let finish;
    const pending = new Promise(resolve => { finish = resolve; });
    const ok = () => new Response(null, { status: 204 });
    const player = await launch(t, options => options.keepalive ? pending : ok());
    const first = player.session();
    player.listeners.get("pagehide")();
    await player.send("ba:newSession");
    await tick();
    assert.notEqual(player.session(), first);
    finish(ok());
    await tick();
    player.listeners.get("pagehide")();
    assert.equal(player.calls.at(-1).url, "/api/v1/sessions/" + player.session() + "/close");
});
