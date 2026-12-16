import assert from "node:assert/strict";
import test from "node:test";
import { setImmediate as tick } from "node:timers/promises";

const origin = "https://game.test";
const sessionId = crypto.randomUUID();

async function launch(t, onStorage, { rejectScore = false } = {}) {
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
        if (url.endsWith("/heartbeat")) {
            events.push("heartbeat");
            return new Response(null, { status: 204 });
        }
        if (url.endsWith("/result")) {
            events.push("result");
            if (rejectScore) return Response.json({ code: "E_DURATION_INVALID" }, { status: 400 });
            return Response.json({ status: "saved", rank: 1 });
        }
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
    return { send, events, listeners };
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

test("restart finishes accepted setting writes before closing the old session", async t => {
    const gate = Promise.withResolvers();
    let data = {};
    let revision = 0;
    const { send, events } = await launch(t, async options => {
        await gate.promise;
        if (options.method === "PUT") {
            data = JSON.parse(options.body);
            revision++;
        }
        return Response.json({ data, revision });
    });
    await send("ba:storage", { op: "set", key: "sound", value: false });
    await send("ba:storage", { op: "set", key: "language", value: "en" });
    await send("ba:newSession");
    await tick();
    assert.deepEqual(events, ["GET"]);
    gate.resolve();
    await tick();
    assert.deepEqual(events, ["GET", "PUT", "GET", "PUT", "close"]);
    assert.deepEqual(data, { sound: false, language: "en" });
});

test("a delayed write cannot cross into the new round or block its storage", async t => {
    const gate = Promise.withResolvers();
    let oldSignal;
    const { send, events } = await launch(t, options => {
        if (!oldSignal) {
            oldSignal = options.signal;
            return gate.promise;
        }
        assert.equal(options.signal.aborted, false);
        return Response.json({ data: {}, revision: 0 });
    });
    t.mock.timers.enable({ apis: ["setTimeout"] });
    await send("ba:storage", { op: "set", key: "sound", value: false });
    await send("ba:newSession");
    await tick();
    assert.deepEqual(events, ["GET"]);
    t.mock.timers.tick(5000);
    await tick();
    assert.equal(oldSignal.aborted, true);
    assert.deepEqual(events, ["GET", "close"]);
    await send("ba:storage", { op: "get", key: "sound" });
    await tick();
    assert.deepEqual(events, ["GET", "close", "GET"]);
    gate.resolve(Response.json({ data: {}, revision: 0 }));
    await tick();
    assert.deepEqual(events, ["GET", "close", "GET"]);
});

const result = {
    value: 5, durationMs: 30000, seed: "seed", eventLog: { v: 1, seed: "seed", events: [] },
};

test("submit credits playtime immediately but lets a pending setting save before result", async t => {
    const gate = Promise.withResolvers();
    const { send, events } = await launch(t, async options => {
        await gate.promise;
        const data = options.method === "PUT" ? JSON.parse(options.body) : {};
        return Response.json({ data, revision: options.method === "PUT" ? 1 : 0 });
    });
    await send("ba:storage", { op: "set", key: "sound", value: false });
    await send("ba:submit", result);
    await tick();
    assert.deepEqual(events, ["GET", "heartbeat"]);
    gate.resolve();
    await tick();
    assert.deepEqual(events, ["GET", "heartbeat", "PUT", "result"]);
});

test("a stalled setting save cannot trap a score or disable storage after a rejected score", async t => {
    const gate = Promise.withResolvers();
    let signal;
    const { send, events } = await launch(t, async options => {
        signal = options.signal;
        await gate.promise;
        return Response.json({ data: {}, revision: 1 });
    }, { rejectScore: true });
    t.mock.timers.enable({ apis: ["setTimeout"] });
    await send("ba:storage", { op: "remove", key: "room" });
    await send("ba:submit", result);
    await tick();
    assert.deepEqual(events, ["GET", "heartbeat"]);
    t.mock.timers.tick(3000);
    await tick();
    assert.deepEqual(events, ["GET", "heartbeat", "result"]);
    assert.equal(signal.aborted, false);
    gate.resolve();
    await tick();
    await send("ba:storage", { op: "get", key: "room" });
    await tick();
    assert.deepEqual(events, ["GET", "heartbeat", "result", "PUT", "GET"]);
});

test("pagehide during the bounded wait never closes ahead of a submitted score", async t => {
    const gate = Promise.withResolvers();
    const { send, events, listeners } = await launch(t, async () => {
        await gate.promise;
        return Response.json({ data: {}, revision: 1 });
    });
    await send("ba:storage", { op: "remove", key: "room" });
    await send("ba:submit", result);
    await tick();
    listeners.get("pagehide")({ persisted: true });
    assert.deepEqual(events, ["GET", "heartbeat"]);
    gate.resolve();
    await tick();
    assert.deepEqual(events, ["GET", "heartbeat", "PUT", "result"]);
});
