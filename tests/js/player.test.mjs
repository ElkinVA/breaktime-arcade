import assert from "node:assert/strict";
import test from "node:test";

const OLD_SESSION = "018f6c2e-6f5a-7c31-9a44-4f1b6e9a0c12";
const NEW_SESSION = "018f6c2e-6f5a-7c31-9a44-4f1b6e9a0c13";
const ORIGIN = "https://game.test";

const listeners = new Map();
const fetchCalls = [];
const posted = [];
let heartbeatMode = "ok";
const frame = {
    dataset: {
        context: JSON.stringify({ sessionId: OLD_SESSION, seed: "old-seed", mode: "guest" }),
        gameId: "archer",
        csrf: "csrf-token",
        src: `${ORIGIN}/v/hash/index.html`,
        sessionId: OLD_SESSION,
    },
    contentWindow: {
        postMessage(data) {
            posted.push(data);
        },
    },
    addEventListener() {},
};

globalThis.document = {
    getElementById() {
        return frame;
    },
    addEventListener(type, callback) {
        listeners.set(type, callback);
    },
    visibilityState: "visible",
};
globalThis.window = {
    addEventListener(type, callback) {
        listeners.set(type, callback);
    },
    removeEventListener(type) {
        listeners.delete(type);
    },
};
let heartbeatTick;
globalThis.setInterval = (callback, interval) => {
    if (interval === 30_000) heartbeatTick = callback;
    return 0;
};

let createCount = 0;
globalThis.fetch = async (url, options = {}) => {
    fetchCalls.push({
        url,
        method: options.method || "GET",
        headers: options.headers || {},
        keepalive: options.keepalive === true,
    });
    const response = (status, payload, headers = {}) => ({
        status,
        ok: status >= 200 && status < 300,
        headers: { get: (name) => headers[name] ?? null },
        json: async () => payload,
    });
    if (
        url.endsWith(`/sessions/${OLD_SESSION}/close`) ||
        url.endsWith(`/sessions/${NEW_SESSION}/close`)
    ) {
        return response(204, null);
    }
    if (url.endsWith("/api/v1/sessions")) {
        const sessionId = createCount++ === 0 ? OLD_SESSION : NEW_SESSION;
        return response(201, {
            sessionId,
            ticket: "ticket-value",
            expires_at: "2026-11-23T00:00:00Z",
        });
    }
    if (url.includes(`/sessions/${OLD_SESSION}/activate`)) {
        return response(200, {
            context: { sessionId: OLD_SESSION, seed: "old-seed", mode: "guest" },
        });
    }
    if (url.includes(`/sessions/${NEW_SESSION}/activate`)) {
        return response(200, {
            context: { sessionId: NEW_SESSION, seed: "new-seed", mode: "guest" },
        });
    }
    if (url.endsWith(`/sessions/${NEW_SESSION}/heartbeat`)) {
        if (heartbeatMode === "transient") {
            return response(500, { code: "E_INTERNAL", message: "temporary" });
        }
        if (heartbeatMode === "expired") {
            return response(410, { code: "E_SESSION_EXPIRED", message: "expired" });
        }
        return response(204, null);
    }
    if (url.endsWith(`/sessions/${NEW_SESSION}/result`)) {
        return response(200, {
            status: "saved",
            rank: 1,
            is_personal_best: true,
            is_record: true,
            trust_level: "client_reported",
        });
    }
    throw new Error(`unexpected fetch: ${url}`);
};

await import("../../static/src/js/player.js");

async function waitForMessageHandler() {
    for (let attempt = 0; attempt < 50; attempt += 1) {
        const handler = listeners.get("message");
        if (typeof handler === "function") {
            return handler;
        }
        await new Promise((resolve) => setTimeout(resolve, 0));
    }
    throw new Error("player message handler did not start");
}

const messageHandler = await waitForMessageHandler();
assert.equal(frame.src, `${frame.dataset.src}&s=${OLD_SESSION}`);

function envelope(type, sessionId, requestId, payload = {}) {
    return {
        source: "ba-sdk",
        protocol: 1,
        type,
        requestId,
        sessionId,
        payload,
    };
}

await messageHandler({
    source: frame.contentWindow,
    origin: ORIGIN,
    data: envelope("ba:hello", OLD_SESSION, crypto.randomUUID()),
});
await new Promise((resolve) => setTimeout(resolve, 0));
const initialContext = posted.find((data) => data.type === "ba:context");
assert.ok(initialContext, "initial context is sent after create/activate");
assert.equal(initialContext.sessionId, OLD_SESSION);

test("newSession closes the old session before creating the next one", async () => {
    const before = fetchCalls.length;
    await messageHandler({
        source: frame.contentWindow,
        origin: ORIGIN,
        data: envelope("ba:newSession", OLD_SESSION, crypto.randomUUID()),
    });
    await new Promise((resolve) => setTimeout(resolve, 20));

    const closeIndex = fetchCalls.findIndex(
        (call, index) => index >= before && call.url.endsWith("/close"),
    );
    const createIndex = fetchCalls.findIndex(
        (call, index) =>
            index >= before && call.url.endsWith("/api/v1/sessions") && call.method === "POST",
    );
    assert.ok(closeIndex >= 0, "old session close was requested");
    assert.ok(createIndex > closeIndex, "new session is created after close");

    const sessionMessage = posted.findLast((data) => data.type === "ba:session");
    assert.ok(sessionMessage, "host sends the new session");
    assert.equal(sessionMessage.sessionId, NEW_SESSION);
});

async function switchToNewSession() {
    await messageHandler({
        source: frame.contentWindow,
        origin: ORIGIN,
        data: envelope("ba:newSession", NEW_SESSION, crypto.randomUUID()),
    });
    await new Promise((resolve) => setTimeout(resolve, 20));
}

async function submit(value = 10) {
    await messageHandler({
        source: frame.contentWindow,
        origin: ORIGIN,
        data: envelope("ba:submit", NEW_SESSION, crypto.randomUUID(), {
            value,
            durationMs: 30000,
            seed: "new-seed",
            eventLog: { v: 1, seed: "new-seed", events: [] },
        }),
    });
}

test("submit sends a final heartbeat before the result", async () => {
    heartbeatMode = "ok";
    await switchToNewSession();
    const before = fetchCalls.length;

    await submit();
    await new Promise((resolve) => setTimeout(resolve, 20));

    const heartbeatIndex = fetchCalls.findIndex(
        (call, index) =>
            index >= before && call.url.endsWith(`/sessions/${NEW_SESSION}/heartbeat`),
    );
    const resultIndex = fetchCalls.findIndex(
        (call, index) => index >= before && call.url.endsWith(`/sessions/${NEW_SESSION}/result`),
    );
    assert.ok(heartbeatIndex >= 0, "final heartbeat was sent");
    assert.ok(resultIndex > heartbeatIndex, "result is sent after the final heartbeat");
});

for (const [delay, attempts] of [[100, 2], [10_000, 1]]) {
    test(`final heartbeat retries after a ${delay} ms loss only within the credit window`, async (t) => {
        await switchToNewSession();
        const original = globalThis.fetch;
        let elapsed = 0;
        let beats = 0;
        let writes = 0;
        t.mock.method(performance, "now", () => elapsed);
        t.mock.method(globalThis, "fetch", async (url, options) => {
            if (url.endsWith("/heartbeat") && ++beats === 1) {
                // The server received the heartbeat at the end of the round.
                elapsed = delay;
                throw new TypeError("lost reply");
            }
            if (url.endsWith("/result")) {
                writes++;
                assert.equal(JSON.parse(options.body).durationMs, 30000);
                if (beats > 1 && elapsed > 5000) {
                    return Response.json({ code: "E_DURATION_INVALID" }, { status: 400 });
                }
            }
            return original(url, options);
        });
        const before = posted.length;
        await submit();
        for (let i = 0; i < 200 && posted.length === before; i++) {
            await new Promise(resolve => setTimeout(resolve, 10));
        }
        assert.equal(posted.length, before + 1);
        assert.equal(posted.at(-1).payload.status, "saved");
        assert.equal(writes, 1);
        assert.equal(beats, attempts);
    });
}

test("a periodic heartbeat cannot retry or start while a score is being saved", { timeout: 5000 }, async (t) => {
    await switchToNewSession();
    const original = globalThis.fetch;
    const pending = Promise.withResolvers();
    const writing = Promise.withResolvers();
    let beats = 0;
    t.mock.method(globalThis, "fetch", async (url, options) => {
        if (url.endsWith("/heartbeat") && ++beats === 1) {
            throw new TypeError("periodic reply lost");
        }
        if (url.endsWith("/result")) {
            writing.resolve();
            await pending.promise;
        }
        return original(url, options);
    });
    const before = posted.length;
    heartbeatTick();
    await submit();
    try {
        await writing.promise;
        heartbeatTick();
        await new Promise(resolve => setTimeout(resolve, 350));
    } finally {
        pending.resolve();
    }
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(posted.length, before + 1);
    assert.equal(posted.at(-1).payload.status, "saved");
    assert.equal(beats, 2, "one periodic heartbeat and the final one");
});

for (const status of ["saved", "guest"]) {
    test(`periodic heartbeats stop after a ${status} result and resume on replay`, async (t) => {
        await switchToNewSession();
        if (status === "guest") {
            const original = globalThis.fetch;
            t.mock.method(globalThis, "fetch", async (url, options) => {
                if (url.endsWith("/result")) {
                    return Response.json({ code: "E_GUEST_FORBIDDEN" }, { status: 403 });
                }
                return original(url, options);
            });
        }
        const before = posted.length;
        await submit();
        await new Promise(resolve => setImmediate(resolve));
        assert.equal(posted.length, before + 1);
        assert.equal(posted.at(-1).payload.status, status);
        const finished = fetchCalls.length;
        await heartbeatTick();
        assert.equal(fetchCalls.length, finished);

        await switchToNewSession();
        const restarted = fetchCalls.length;
        await heartbeatTick();
        assert.equal(fetchCalls.length, restarted + 1);
        assert.equal(fetchCalls.at(-1).url, `/api/v1/sessions/${NEW_SESSION}/heartbeat`);
    });
}

async function activity(paused) {
    await messageHandler({
        source: frame.contentWindow,
        origin: ORIGIN,
        data: envelope("ba:activity", NEW_SESSION, crypto.randomUUID(), { paused }),
    });
}

test("the first activity sample excludes iframe startup once per round", async (t) => {
    let now = 100;
    t.mock.method(performance, "now", () => now);
    await switchToNewSession();
    now += 6100;
    await activity(false);
    now += 12500;
    await activity(false);
    await heartbeatTick();
    assert.equal(fetchCalls.at(-1).headers["X-BA-Activity"], "1:6100");
    now += 500;
    await activity(true);
    now += 3000;
    await activity(false);
    await heartbeatTick();
    assert.equal(fetchCalls.at(-1).headers["X-BA-Activity"], "2:9100");

    await switchToNewSession();
    now += 120;
    await activity(false);
    await heartbeatTick();
    assert.equal(fetchCalls.at(-1).headers["X-BA-Activity"], "1:120");

    // A client opting in late cannot deduct time already sampled as legacy.
    await switchToNewSession();
    now += 30000;
    await heartbeatTick();
    assert.equal(fetchCalls.at(-1).headers["X-BA-Activity"], undefined);
    now += 1000;
    await activity(false);
    await heartbeatTick();
    assert.equal(fetchCalls.at(-1).headers["X-BA-Activity"], "1:0");
});

test("game and page pauses overlap once, including a tick skipped while hidden", async (t) => {
    let now = 0;
    t.mock.method(performance, "now", () => now);
    await switchToNewSession();
    const samples = () => fetchCalls.slice(before)
        .filter(call => call.url.endsWith("/heartbeat"))
        .map(call => call.headers["X-BA-Activity"]);
    const before = fetchCalls.length;
    await activity(false);
    now = 19000;
    await activity(true);
    now = 21000;
    document.visibilityState = "hidden";
    listeners.get("visibilitychange")();
    now = 30000;
    await heartbeatTick();
    assert.deepEqual(samples(), []);
    now = 61000;
    document.visibilityState = "visible";
    listeners.get("visibilitychange")();
    assert.deepEqual(samples(), []);
    now = 62000;
    await activity(false);
    await new Promise(resolve => setImmediate(resolve));
    assert.deepEqual(samples(), ["1:43000"]);
    now = 64000;
    await activity(true);
    now = 65000;
    await activity(true);
    now = 66000;
    await activity(false);
    now = 71000;
    await submit();
    await new Promise(resolve => setImmediate(resolve));
    assert.deepEqual(samples(), ["1:43000", "2:45000"]);
    assert.equal(posted.at(-1).payload.status, "saved");
    await switchToNewSession();
    await heartbeatTick();
    assert.equal(samples().at(-1), undefined, "a legacy session sends no pause header");
    await activity(false);
    await heartbeatTick();
    assert.equal(samples().at(-1), "1:0");
});

test("periodic and final heartbeats count an open pause once and retry the same sample", async (t) => {
    let now = 0;
    t.mock.method(performance, "now", () => now);
    await switchToNewSession();
    const original = globalThis.fetch;
    const samples = [];
    t.mock.method(globalThis, "fetch", async (url, opts) => {
        if (url.endsWith("/heartbeat")) {
            samples.push(opts.headers["X-BA-Activity"]);
            if (samples.length === 2) throw new TypeError("lost reply");
        }
        return original(url, opts);
    });
    await activity(false);
    now = 21000;
    await activity(true);
    now = 30000;
    await heartbeatTick();
    now = 33000;
    await activity(false);
    now = 42000;
    const before = posted.length;
    await submit();
    for (let i = 0; i < 100 && posted.length === before; i++) {
        await new Promise(resolve => setTimeout(resolve, 10));
    }
    assert.equal(posted.at(-1).payload.status, "saved");
    assert.deepEqual(samples, ["1:9000", "2:12000", "2:12000"]);
});

test("a stalled final heartbeat gives way to a single result write", { timeout: 8000 }, async (t) => {
    await switchToNewSession();
    const original = globalThis.fetch;
    let beats = 0;
    let writes = 0;
    let aborted = false;
    t.mock.method(globalThis, "fetch", async (url, options) => {
        if (url.endsWith("/heartbeat")) {
            beats++;
            return new Promise((resolve, reject) => {
                options.signal.addEventListener("abort", () => {
                    aborted = true;
                    reject(options.signal.reason);
                }, { once: true });
            });
        }
        if (url.endsWith("/result")) writes++;
        return original(url, options);
    });
    const before = posted.length;
    await submit();
    for (let i = 0; i < 250 && posted.length === before; i++) {
        await new Promise(resolve => setTimeout(resolve, 20));
    }
    assert.ok(aborted);
    assert.equal(beats, 1);
    assert.equal(writes, 1);
    assert.equal(posted.length, before + 1);
    assert.equal(posted.at(-1).payload.status, "saved");
});

test("an interrupted result body retries the same write and replies once", async () => {
    heartbeatMode = "ok";
    await switchToNewSession();
    const original = globalThis.fetch;
    const writes = [];
    globalThis.fetch = async (url, options) => {
        if (url.endsWith("/result")) {
            writes.push(options);
            if (writes.length === 1) {
                return new Response('{"status":"sa', {status: 200});
            }
        }
        return original(url, options);
    };
    try {
        const before = posted.length;
        await submit();
        for (let i = 0; i < 100 && posted.length === before; i++) {
            await new Promise(resolve => setTimeout(resolve, 10));
        }
        assert.equal(writes.length, 2);
        assert.ok(writes[0].headers["Idempotency-Key"]);
        assert.equal(writes[0].headers["Idempotency-Key"], writes[1].headers["Idempotency-Key"]);
        assert.equal(writes[0].body, writes[1].body);
        assert.equal(posted.length, before + 1);
        assert.equal(posted.at(-1).type, "ba:result");
        assert.equal(posted.at(-1).payload.status, "saved");
    } finally {
        globalThis.fetch = original;
    }
});

test("only an identical retry recovers a finished session after all responses break", async () => {
    await switchToNewSession();
    const original = globalThis.fetch;
    const writes = [];
    let finished = true;
    let expired = false;
    globalThis.fetch = async (url, options) => {
        if (expired && url.endsWith("/heartbeat")) {
            return Response.json({ code: "E_SESSION_EXPIRED" }, { status: 410 });
        }
        if (finished && url.endsWith("/heartbeat")) {
            return Response.json({ code: "E_SESSION_FINISHED", message: "finished" }, { status: 410 });
        }
        if (url.endsWith("/result")) {
            finished = true;
            writes.push(options);
            if (writes.length <= 3) return new Response('{"status":', { status: 200 });
            if (writes.length === 5) return Response.json({ code: "E_SCORE_RANGE" }, { status: 400 });
        }
        return original(url, options);
    };
    async function reply(value) {
        const before = posted.length;
        await submit(value);
        for (let i = 0; i < 300 && posted.length === before; i++) {
            await new Promise(resolve => setTimeout(resolve, 10));
        }
        assert.equal(posted.length, before + 1);
        return posted.at(-1);
    }
    try {
        assert.equal((await reply(10)).payload.code, "E_SESSION_FINISHED");
        assert.equal(writes.length, 0);
        finished = false;
        assert.equal((await reply(10)).payload.code, "E_INTERNAL");
        assert.equal(writes.length, 3);
        expired = true;
        assert.equal((await reply(10)).payload.code, "E_SESSION_EXPIRED");
        expired = false;
        assert.equal((await reply(11)).payload.code, "E_SESSION_FINISHED");
        assert.equal(writes.length, 3);
        assert.equal((await reply(10)).payload.status, "saved");
        assert.equal(writes.length, 4);
        for (const write of writes) {
            assert.equal(write.headers["Idempotency-Key"], writes[0].headers["Idempotency-Key"]);
            assert.equal(write.body, writes[0].body);
        }
        // A failed heartbeat must not let a different score reuse the saved key.
        await switchToNewSession();
        finished = false;
        assert.equal((await reply(10)).payload.code, "E_SCORE_RANGE");
        finished = false;
        heartbeatMode = "transient";
        await reply(11);
        assert.equal(writes.length, 6);
        assert.notEqual(writes[5].headers["Idempotency-Key"], writes[4].headers["Idempotency-Key"]);
    } finally {
        heartbeatMode = "ok";
        globalThis.fetch = original;
    }
});

test("a transient final heartbeat failure still attempts the result", async () => {
    heartbeatMode = "transient";
    await switchToNewSession();
    const before = fetchCalls.length;

    await submit();
    await new Promise((resolve) => setTimeout(resolve, 1200));

    const resultIndex = fetchCalls.findIndex(
        (call, index) => index >= before && call.url.endsWith(`/sessions/${NEW_SESSION}/result`),
    );
    assert.ok(resultIndex >= 0, "result is attempted after a transient heartbeat failure");
    heartbeatMode = "ok";
});

test("pagehide sends a best-effort close request", () => {
    const before = fetchCalls.length;
    const pageHide = listeners.get("pagehide");
    assert.equal(typeof pageHide, "function");
    pageHide();
    const closeCall = fetchCalls
        .slice(before)
        .find((call) => call.url.endsWith(`/sessions/${NEW_SESSION}/close`));
    assert.ok(closeCall, "close request was sent on pagehide");
    assert.equal(closeCall.headers["X-CSRFToken"], "csrf-token");
    assert.equal(closeCall.keepalive, true);
});

test("an expired final heartbeat skips the result", async () => {
    heartbeatMode = "expired";
    await switchToNewSession();
    const before = fetchCalls.length;

    await submit();
    await new Promise((resolve) => setTimeout(resolve, 20));

    const resultIndex = fetchCalls.findIndex(
        (call, index) => index >= before && call.url.endsWith(`/sessions/${NEW_SESSION}/result`),
    );
    assert.equal(resultIndex, -1, "result is not sent after an expired heartbeat");
    const error = posted.findLast((data) => data.type === "ba:error");
    assert.ok(error, JSON.stringify(posted.slice(-4)));
    assert.equal(error.payload.code, "E_SESSION_EXPIRED");
    heartbeatMode = "ok";
});

test("toolbar waits for close, preserves modified clicks and ignores a second tap", async () => {
    const catalog = { href: "/ru/games/", hasAttribute: () => false,
        classList: { contains: (name) => name === "player-catalog" } };
    const destinations = [];
    document.querySelector = (selector) => selector === ".player-catalog" ? catalog : null;
    window.location = { replace: (url) => destinations.push(url) };
    let prevented = 0;
    const click = listeners.get("click");
    const event = { target: { closest: () => catalog }, button: 0,
        preventDefault: () => { prevented += 1; } };
    click({ ...event, ctrlKey: true });
    click({ ...event, button: 1 });
    assert.equal(prevented, 0);
    const original = globalThis.fetch;
    let closes = 0;
    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    globalThis.fetch = async (url, options) => {
        if (url.endsWith("/close")) {
            closes += 1;
            await gate;
        }
        return original(url, options);
    };
    try {
        click(event);
        click(event);
        await new Promise((resolve) => setImmediate(resolve));
        assert.equal(prevented, 2);
        assert.equal(closes, 1);
        assert.deepEqual(destinations, []);
        release();
        await new Promise((resolve) => setImmediate(resolve));
        assert.deepEqual(destinations, [catalog.href]);
    } finally {
        release();
        globalThis.fetch = original;
    }
});

test("only a persisted pageshow reloads a player closed on pagehide", () => {
    const saved = window.location;
    let reloads = 0;
    try {
        window.location = { reload: () => { reloads += 1; } };
        listeners.get("pageshow")({ persisted: false });
        assert.equal(reloads, 0);
        listeners.get("pageshow")({ persisted: true });
        assert.equal(reloads, 1);
    } finally {
        window.location = saved;
    }
});
