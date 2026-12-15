import assert from "node:assert/strict";
import test from "node:test";
import { setImmediate as tick } from "node:timers/promises";

const origin = "https://game.test";
const sessionId = crypto.randomUUID();

async function launch(t, onStorage) {
    const listeners = new Map();
    const frame = {
        dataset: { gameId: "archer", src: origin + "/v/hash/index.html" },
        contentWindow: { postMessage() {} },
    };
    const events = [];
    globalThis.document = {
        getElementById: id => id === "game-frame" ? frame : null,
        querySelector: () => ({ href: "/games/" }),
        addEventListener() {},
    };
    globalThis.window = {
        addEventListener: (name, fn) => listeners.set(name, fn),
        removeEventListener: name => listeners.delete(name),
        location: { replace: () => events.push("navigate") },
    };
    t.mock.method(globalThis, "setInterval", () => 0);
    t.mock.method(globalThis, "fetch", async (url, options) => {
        if (url.endsWith("/sessions")) return Response.json({ sessionId, ticket: "ticket" });
        if (url.endsWith("/activate")) return Response.json({ context: { sessionId } });
        if (url.endsWith("/close")) {
            events.push("close");
            return new Response(null, { status: 204 });
        }
        if (!url.endsWith("/storage")) throw new Error("Unexpected request");
        events.push(options.method || "GET");
        return onStorage(options);
    });
    await import("../../static/src/js/player.js?" + crypto.randomUUID());
    await tick();
    const send = (type, payload = {}) => listeners.get("message")({
        source: frame.contentWindow, origin,
        data: { type, source: "ba-sdk", protocol: 1, requestId: crypto.randomUUID(), sessionId, payload },
    });
    await send("ba:hello");
    return { send, events };
}

test("exit finishes both accepted room removals before closing, ignoring late writes", async t => {
    let release;
    const gate = new Promise(resolve => { release = resolve; });
    let data = { room: "abc", intent: "pending", sound: true };
    let revision = 1;
    const { send, events } = await launch(t, async options => {
        await gate;
        if (options.method === "PUT") {
            data = JSON.parse(options.body);
            revision++;
        }
        return Response.json({ data, revision });
    });
    await send("ba:storage", { op: "remove", key: "room" });
    await send("ba:storage", { op: "remove", key: "intent" });
    await send("ba:exit");
    await send("ba:storage", { op: "remove", key: "sound" });
    await tick();
    assert.deepEqual(events, ["GET"]);
    release();
    await tick();
    assert.deepEqual(events, ["GET", "PUT", "GET", "PUT", "close", "navigate"]);
    assert.deepEqual(data, { sound: true });
});

test("a stalled storage read cannot trap the player or write after exit", async t => {
    let release, signal;
    const { send, events } = await launch(t, options => {
        signal = options.signal;
        return new Promise(resolve => { release = resolve; });
    });
    t.mock.timers.enable({ apis: ["setTimeout"] });
    await send("ba:storage", { op: "remove", key: "room" });
    await send("ba:exit");
    await tick();
    t.mock.timers.tick(5000);
    await tick();
    assert.deepEqual(events, ["GET", "close", "navigate"]);
    assert.equal(signal.aborted, true);
    release(Response.json({ data: { room: "abc" }, revision: 1 }));
    await tick();
    assert.deepEqual(events, ["GET", "close", "navigate"]);
});
