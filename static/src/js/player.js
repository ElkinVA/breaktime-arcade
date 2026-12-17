/* Portal-side player host. Owns the launch ticket and talks to the APIs. */
import { HostBridge, isUuid } from "./host_protocol.js";
import { roomApiRequest } from "./room_api.js";

const API_TIMEOUT_MS = 10_000;
// Allow short retries, leaving headroom under the server's 5s duration tolerance.
const FINAL_HEARTBEAT_MS = 3_000;
const GAME_HELLO_TIMEOUT_MS = 20_000;
const STORAGE_DRAIN_TIMEOUT_MS = 3_000;

let frame = document.getElementById("game-frame");
if (frame) {
    const gameId = frame.dataset.gameId;
    const csrf = frame.dataset.csrf || "";
    const runtimeUrl = frame.dataset.src;
    // Localized by the play page via {% ba_t %}; never hardcode a language here.
    const startErrorMessage = frame.dataset.startError || "";
    const runtime = new URL(runtimeUrl);
    const iframeOrigin = runtime.origin;
    const runtimeHash = runtime.pathname.split("/")[2];
    let helloTimer;
    let sessionId = "";
    let currentContext = {};
    let bridge = null;
    const lastSubmissions = new Map();
    const submissionChains = new Map();
    let sessionSwitch = Promise.resolve();
    let exitRequested = false;
    let closedSession = "";
    let pendingActivation = null;
    let exitPromise = null;
    let periodicHeartbeat = null;
    let heartbeatTimer;
    let activity = null;
    let awaitingStartSince = null;

    // Games opt in by announcing their initial state. The iframe never supplies
    // a duration. Hidden time and a game pause form a single interval.
    function updateActivity(paused) {
        const now = performance.now();
        if (!activity) {
            // The server activates the session before iframe navigation. A game
            // that announces round start must not be credited for loading.
            const loading = Math.max(0, now - (awaitingStartSince ?? now));
            activity = { sequence: 0, total: loading, since: null, lastSample: now };
        }
        activity.paused = paused;
        if (paused || document.visibilityState !== "visible") {
            activity.since ??= now;
        } else if (activity.since !== null) {
            activity.total += now - activity.since;
            activity.since = null;
            // A hidden or offline tab may have skipped the last tick. Avoid a
            // gap of up to 60 active seconds across the 45-second server cap.
            if (now - activity.lastSample >= 30000) {
                globalThis.clearInterval(heartbeatTimer);
                startHeartbeat();
                void periodicTick();
            }
        }
    }

    function heartbeatHeaders() {
        // Never subtract a previously sampled legacy interval on late opt-in.
        awaitingStartSince = null;
        if (!activity) return headers();
        const now = performance.now();
        activity.lastSample = now;
        const open = activity.since === null ? 0 : now - activity.since;
        const pausedMs = Math.floor(activity.total + open);
        // api() reuses these headers on retry. Only a new sample advances the sequence.
        return headers({ "X-BA-Activity": `${++activity.sequence}:${pausedMs}` });
    }

    function headers(extra = {}) {
        return {
            "Content-Type": "application/json",
            "X-CSRFToken": csrf,
            ...extra,
        };
    }

    async function api(path, options = {}, retryUntil = Infinity) {
        const canRetry = options.retry !== false;
        const requestOptions = { ...options };
        delete requestOptions.fallbackMessage;
        delete requestOptions.retry;
        let lastError;
        for (let attempt = 0; attempt < 3; attempt += 1) {
            // Suspended tabs may resume long after a retry timer was due.
            if (attempt > 0 && retryUntil !== Infinity && performance.now() >= retryUntil) {
                throw lastError;
            }
            try {
                const request = {
                    credentials: "same-origin",
                    ...requestOptions,
                };
                // A blackholed request must not block a restart forever: every
                // attempt gets its own timeout, then api() retries/fails.
                request.signal?.throwIfAborted();
                const timeout = AbortSignal.timeout(API_TIMEOUT_MS);
                request.signal = request.signal ? AbortSignal.any([request.signal, timeout]) : timeout;
                const response = await fetch(path, request);
                let payload = null;
                if (response.status !== 204) {
                    try {
                        payload = await response.json();
                    } catch {
                        // Fetch can resolve before the body is interrupted. Route
                        // an unreadable success through the same bounded retry
                        // policy as a lost response, without exposing body text.
                        // For HTTP errors keep the status (including 409/410).
                        if (response.ok) {
                            throw new Error(options.fallbackMessage || "Incomplete response");
                        }
                    }
                }
                if (response.ok) {
                    return { response, payload };
                }
                const error = new Error(payload?.message || options.fallbackMessage || "request failed");
                error.code = payload?.code || "E_INTERNAL";
                error.status = response.status;
                error.retried = attempt > 0;
                if (response.status < 500 || !canRetry || attempt === 2) {
                    throw error;
                }
                lastError = error;
            } catch (error) {
                if (requestOptions.signal?.aborted || (error.status && error.status < 500)) {
                    throw error;
                }
                lastError = error;
                if (!canRetry || attempt === 2) {
                    throw error;
                }
            }
            await new Promise((resolve) => globalThis.setTimeout(resolve, 200 * 2 ** attempt));
        }
        throw lastError;
    }

    async function createSession() {
        // Creation is safely retryable: a lost response can leave a CREATED
        // orphan, not an ACTIVE session; activation remains single-shot.
        const created = await api("/api/v1/sessions", {
            fallbackMessage: startErrorMessage,
            method: "POST",
            headers: headers(),
            body: JSON.stringify({ game_id: gameId, runtime_hash: runtimeHash }),
        });
        const issued = created.payload;
        if (!isUuid(issued?.sessionId) || !issued.ticket) {
            throw new Error(startErrorMessage);
        }
        // The server can consume the ticket before the activation reply is lost.
        // Keep this ID separate from the session currently known to the SDK.
        const pending = { id: issued.sessionId, abandoned: false, closing: false };
        pendingActivation = pending;
        try {
            const activated = await api(
                `/api/v1/sessions/${pending.id}/activate`,
                {
                    method: "POST",
                    headers: headers(),
                    body: JSON.stringify({
                        ticket: issued.ticket,
                        binding_nonce: crypto.randomUUID().replaceAll("-", ""),
                    }),
                    fallbackMessage: startErrorMessage,
                    retry: false,
                },
            );
            const context = activated.payload?.context;
            if (pending.abandoned || context?.sessionId !== pending.id) {
                throw new Error(startErrorMessage);
            }
            pendingActivation = null;
            periodicHeartbeat?.abort();
            sessionId = pending.id;
            activity = null;
            awaitingStartSince = performance.now();
            closedSession = "";
            currentContext = context;
        } catch (error) {
            if (!pending.abandoned) {
                if ([400, 401, 403, 404, 409, 410, 429].includes(error.status)) {
                    pendingActivation = null;
                } else {
                    abandonActivation(pending);
                    if (startErrorMessage) {
                        throw new Error(startErrorMessage, { cause: error });
                    }
                }
            }
            throw error;
        }
        return { sessionId, seed: currentContext.seed, context: currentContext };
    }

    function submitResult(requestId, payload) {
        const requestSession = sessionId;
        const previous = submissionChains.get(requestSession) || Promise.resolve();
        const promise = previous
            .catch(() => undefined)
            .then(() => submitResultFor(requestSession, requestId, payload));
        submissionChains.set(requestSession, promise);
        promise
            .finally(() => {
                if (submissionChains.get(requestSession) === promise) {
                    submissionChains.delete(requestSession);
                }
            })
            .catch(() => undefined);
        return promise;
    }

    async function waitForSubmission(targetSession) {
        // A submission can arrive while we await an earlier one, so re-check
        // the chain instead of awaiting only the promise seen at entry.
        for (;;) {
            const pending = submissionChains.get(targetSession);
            if (!pending) {
                return;
            }
            await pending.catch(() => undefined);
            if (submissionChains.get(targetSession) === pending) {
                return;
            }
        }
    }

    async function submitResultFor(requestSession, requestId, payload) {
        try {
            const body = JSON.stringify({
                value: payload.value,
                durationMs: payload.durationMs,
                eventLog: payload.eventLog,
                seed: payload.seed,
                ...(payload.clientMeta ? { clientMeta: payload.clientMeta } : {}),
            });
            const previous = lastSubmissions.get(requestSession);
            const replay = previous?.body === body;
            // A lost response can mean the server already credited the
            // entire round. A late retry would add time after play stopped.
            periodicHeartbeat?.abort();
            const deadline = performance.now() + FINAL_HEARTBEAT_MS;
            try {
                await api(
                    `/api/v1/sessions/${requestSession}/heartbeat`,
                    {
                        method: "POST",
                        headers: heartbeatHeaders(),
                        signal: AbortSignal.timeout(FINAL_HEARTBEAT_MS),
                    },
                    deadline,
                );
            } catch (error) {
                // All responses may have been lost after the server committed.
                // Only the original write can recover that stored response.
                if (error.status === 410 && !(replay && error.code === "E_SESSION_FINISHED")) {
                    throw error;
                }
            }
            // A successful result ends storage access. Credit the playtime
            // first, then give accepted writes a bounded chance to finish.
            // Guest and rejected scores can still use the same storage queue.
            await finishStorage(lastStorageWrite, { abortOnTimeout: false });
            const idempotencyKey = replay ? previous.key : crypto.randomUUID();
            lastSubmissions.set(requestSession, { key: idempotencyKey, body });
            const { payload: result } = await api(
                `/api/v1/sessions/${requestSession}/result`,
                {
                    method: "POST",
                    headers: headers({ "Idempotency-Key": idempotencyKey }),
                    body,
                },
            );
            // A response from a superseded session must not touch the new round.
            if (sessionId !== requestSession) {
                bridge.sendError(requestId, "E_SESSION_FINISHED", "Session is closed");
                return;
            }
            bridge.sendResult(requestId, {
                status: result.status,
                rank: result.rank ?? null,
                isPersonalBest: Boolean(result.is_personal_best),
                isRecord: Boolean(result.is_record),
                trustLevel: result.trust_level ?? "client_reported",
            });
        } catch (error) {
            if (sessionId !== requestSession) {
                bridge.sendError(requestId, "E_SESSION_FINISHED", "Session is closed");
                return;
            }
            if (error.code === "E_GUEST_FORBIDDEN") {
                bridge.sendResult(requestId, {
                    status: "guest",
                    code: "E_GUEST_FORBIDDEN",
                    rank: null,
                    isPersonalBest: false,
                    isRecord: false,
                    trustLevel: "client_reported",
                });
                return;
            }
            bridge.sendError(requestId, error.code || "E_INTERNAL", error.message);
        }
    }

    async function leaderboard(requestId, payload) {
        const requestSession = sessionId;
        try {
            if (payload.bestOnly) {
                const { payload: best } = await api(
                    `/api/v1/games/${gameId}/me/best`,
                    { headers: { Accept: "application/json" } },
                );
                if (sessionId !== requestSession) {
                    return;
                }
                const hasBest = best?.value !== null && best?.value !== undefined;
                bridge.sendLeaderboardData(requestId, {
                    entries: hasBest
                        ? [
                              {
                                  rank: best.rank,
                                  nickname: null,
                                  value: best.value,
                                  achievedAt: best.achieved_at ?? null,
                              },
                          ]
                        : [],
                    myRank: hasBest ? (best.rank ?? null) : null,
                });
                return;
            }
            const limit = payload.limit ?? 10;
            const { payload: board } = await api(
                `/api/v1/games/${gameId}/leaderboard?limit=${encodeURIComponent(limit)}`,
                { headers: { Accept: "application/json" } },
            );
            if (sessionId !== requestSession) {
                return;
            }
            bridge.sendLeaderboardData(requestId, {
                entries: (board.entries ?? []).map((entry) => ({
                    rank: entry.rank,
                    nickname: entry.nickname,
                    value: entry.value,
                    achievedAt: entry.achieved_at,
                    trustLevel: entry.trust_level,
                })),
                myRank: board.me?.rank ?? null,
            });
        } catch (error) {
            if (sessionId !== requestSession) {
                return;
            }
            bridge.sendError(requestId, error.code || "E_INTERNAL", error.message);
        }
    }

    // All keys share one revision. Finish each read-modify-write before the
    // next SDK operation reads storage, including simultaneous room cleanup.
    let storageExit = new AbortController();
    let lastStorageWrite = null;
    let storageQueue = Promise.resolve();
    function enqueueStorage(requestId, payload) {
        if (exitRequested) return;
        const owner = sessionId;
        const signal = storageExit.signal;
        storageQueue = storageQueue.then(() => {
            if (owner === sessionId && !signal.aborted) {
                return storage(requestId, payload, signal);
            }
        });
        if (payload.op !== "get") lastStorageWrite = storageQueue;
    }

    async function finishStorage(pending = storageQueue, { abortOnTimeout = true } = {}) {
        if (!pending) return;
        const controller = storageExit;
        // Leaving a room queues two removals. Closing the session between
        // them makes the server reject the second write. Bound the entire
        // queue so a disconnected player can still return to the portal.
        let timer;
        const deadline = new Promise(resolve => {
            timer = globalThis.setTimeout(() => {
                if (abortOnTimeout) controller.abort();
                resolve();
            }, STORAGE_DRAIN_TIMEOUT_MS);
        });
        try {
            await Promise.race([pending, deadline]);
        } finally {
            globalThis.clearTimeout(timer);
        }
    }

    function sameJson(a, b) {
        if (a === b) return true;
        if (!a || !b || typeof a !== "object" || typeof b !== "object" ||
            Array.isArray(a) !== Array.isArray(b)) return false;
        const keys = Object.keys(a);
        return keys.length === Object.keys(b).length &&
            keys.every(key => Object.hasOwn(b, key) && sameJson(a[key], b[key]));
    }

    async function confirmStorageWrite(error, payload, requestSession, signal) {
        // A lost PUT response can make the retry conflict with our own write.
        // Never overwrite another tab's changes or retry a genuine conflict.
        if (signal.aborted || sessionId !== requestSession || !error.retried || error.code !== "E_STORAGE_CONFLICT") {
            throw error;
        }
        const latest = await api(`/api/v1/games/${gameId}/storage`, {
            signal, headers: { Accept: "application/json" }, retry: false,
        });
        const data = latest.payload?.data;
        if (!data || typeof data !== "object") throw error;
        const present = Object.hasOwn(data, payload.key);
        const matches = payload.op === "remove"
            ? !present
            : present && sameJson(data[payload.key], payload.value);
        if (!matches) throw error;
        return latest;
    }

    async function storage(requestId, payload, signal) {
        const requestSession = sessionId;
        try {
            const { response, payload: current } = await api(
                `/api/v1/games/${gameId}/storage`,
                { signal, headers: { Accept: "application/json" } },
            );
            if (signal.aborted || sessionId !== requestSession) {
                return;
            }
            const data = current.data && typeof current.data === "object" ? current.data : {};
            if (payload.op === "get") {
                bridge.sendStorageData(requestId, {
                    value: Object.prototype.hasOwnProperty.call(data, payload.key)
                        ? data[payload.key]
                        : null,
                    revision: current.revision ?? 0,
                });
                return;
            }
            const next = { ...data };
            if (payload.op === "set") {
                next[payload.key] = payload.value;
            } else {
                delete next[payload.key];
            }
            const { payload: saved } = await api(
                `/api/v1/games/${gameId}/storage`,
                {
                    method: "PUT",
                    signal,
                    headers: headers({
                        "If-Match":
                            current.revision === 0
                                ? "*"
                                : response.headers.get("ETag") || `"${current.revision ?? 0}"`,
                    }),
                    body: JSON.stringify(next),
                },
            ).catch(error => confirmStorageWrite(error, payload, requestSession, signal));
            if (signal.aborted || sessionId !== requestSession) {
                return;
            }
            bridge.sendStorageData(requestId, {
                value: payload.op === "set" ? saved.data?.[payload.key] : null,
                revision: saved.revision ?? 0,
            });
        } catch (error) {
            if (signal.aborted || sessionId !== requestSession) {
                return;
            }
            bridge.sendError(requestId, error.code || "E_INTERNAL", error.message);
        }
    }

    function newSession(requestId) {
        // Exit is terminal: a restart that was requested before exit must not
        // create a session after the player has left.
        if (exitRequested) {
            bridge?.sendError(requestId, "E_SESSION_FINISHED", "Session is closed");
            return Promise.resolve();
        }
        // Serialize restarts: two quick newSession messages must not both
        // close the same session and create two replacements.
        sessionSwitch = sessionSwitch
            .catch(() => undefined)
            .then(() => performNewSession(requestId));
        return sessionSwitch;
    }

    async function performNewSession(requestId) {
        try {
            // Finish the previous active session before opening the next one.
            // Otherwise guest replays accumulate active sessions and hit the
            // three-session cap. An in-flight result for that session must
            // settle first: closing it early would turn a valid submission
            // into E_SESSION_EXPIRED and lose the score.
            const previousSession = sessionId;
            if (exitRequested) {
                bridge?.sendError(requestId, "E_SESSION_FINISHED", "Session is closed");
                return;
            }
            // The storage API needs an active session. Drain writes already
            // accepted, including reads they depend on, but not unrelated reads.
            await finishStorage(lastStorageWrite);
            await waitForSubmission(previousSession);
            if (exitRequested) {
                bridge?.sendError(requestId, "E_SESSION_FINISHED", "Session is closed");
                return;
            }
            storageExit.abort();
            await closeSession(previousSession);
            lastSubmissions.delete(previousSession);
            if (exitRequested) {
                bridge?.sendError(requestId, "E_SESSION_FINISHED", "Session is closed");
                return;
            }
            const created = await createSession();
            if (exitRequested) {
                // Exit arrived while the replacement was being created. Close
                // it instead of announcing a session the player already left.
                await closeSession(created.sessionId);
                lastSubmissions.delete(created.sessionId);
                bridge?.sendError(requestId, "E_SESSION_FINISHED", "Session is closed");
                return;
            }
            storageExit = new AbortController();
            storageQueue = Promise.resolve();
            lastStorageWrite = null;
            bridge.sendSession(requestId, created);
        } catch (error) {
            bridge?.sendError(requestId, error.code || "E_INTERNAL", error.message);
            if (error.code === "E_GAME_UPDATED" && !exitRequested) {
                failLaunch();
            }
        }
    }

    function exitSession(destination = ".player-back") {
        if (exitPromise) {
            return exitPromise;
        }
        exitRequested = true;
        exitPromise = sessionSwitch
            .catch(() => undefined)
            .then(() => performExit(destination));
        sessionSwitch = exitPromise;
        return exitPromise;
    }

    async function performExit(destination) {
        const current = sessionId;
        await Promise.all([waitForSubmission(current), finishStorage()]);
        await closeSession(current);
        lastSubmissions.delete(current);
        bridge?.markExited();
        // Use the localized portal link, never a destination supplied by the game.
        // Back should not restore a player whose SDK has permanently exited.
        const link = document.querySelector(destination);
        if (link) {
            window.location.replace(link.href);
        }
    }

    async function closeSession(targetSession = sessionId) {
        if (!targetSession || closedSession === targetSession) {
            return;
        }
        try {
            await api(`/api/v1/sessions/${targetSession}/close`, {
                method: "POST",
                headers: headers(),
                retry: false,
            });
            closedSession = targetSession;
        } catch {
            /* pagehide can still retry an unconfirmed close */
        }
    }

    function startHeartbeat() {
        heartbeatTimer = globalThis.setInterval(periodicTick, 30000);
    }

    async function periodicTick() {
        if (
            exitRequested ||
            bridge.state !== "active" ||
            sessionId === closedSession ||
            document.visibilityState !== "visible" ||
            globalThis.navigator?.onLine === false ||
            submissionChains.has(sessionId) ||
            periodicHeartbeat
        ) {
            return;
        }
        periodicHeartbeat = new AbortController();
        try {
            await api(`/api/v1/sessions/${sessionId}/heartbeat`, {
                method: "POST",
                headers: heartbeatHeaders(),
                signal: periodicHeartbeat.signal,
            });
        } catch {
            /* session expiry is surfaced by the next SDK request */
        } finally {
            periodicHeartbeat = null;
        }
    }

    function failLaunch() {
        exitRequested = true;
        bridge?.markExited();
        showPlayerError(startErrorMessage);
        document.querySelector(".player-retry")?.focus();
        void closeSession();
    }

    function showPlayerError(message) {
        const status = document.getElementById("player-status");
        if (status) {
            status.hidden = false;
            status.textContent = message || startErrorMessage;
        }
    }

    async function roomRequest(requestId, payload) {
        try {
            if (payload?.op === "create" && payload.gameId !== gameId) {
                const error = new Error("room game does not match the active game");
                error.code = "E_INVALID_REQUEST";
                throw error;
            }
            const request = roomApiRequest(payload, requestId);
            const options = {
                method: request.method,
                headers: headers(),
                retry: request.retry,
            };
            if (request.body !== null) {
                options.body = JSON.stringify(request.body);
            }
            const result = await api(request.path, options);
            bridge.sendRoomData(requestId, result.payload ?? {});
        } catch (error) {
            bridge.sendError(requestId, error.code || "E_INTERNAL", error.message || "room error");
        }
    }

    function createBridge() {
        return new HostBridge({
            iframe: frame,
            iframeOrigin,
            sessionId,
            onMessage(type, payload, requestId) {
                if (type === "ba:hello") {
                    globalThis.clearTimeout(helloTimer);
                    bridge.sendContext(currentContext, requestId);
                } else if (type === "ba:activity") {
                    updateActivity(payload.paused);
                } else if (type === "ba:submit") {
                    void submitResult(requestId, payload);
                } else if (type === "ba:leaderboard") {
                    void leaderboard(requestId, payload);
                } else if (type === "ba:storage") {
                    enqueueStorage(requestId, payload);
                } else if (type === "ba:newSession") {
                    void newSession(requestId);
                } else if (type === "ba:exit") {
                    void exitSession();
                } else if (type === "ba:room") {
                    void roomRequest(requestId, payload);
                }
            },
        });
    }

    async function start() {
        try {
            const created = await createSession();
            // History traversal can load the previous child document before
            // activation. Changing only #s would leave its SDK on the old ID.
            if (window.performance?.getEntriesByType?.("navigation")[0]?.type === "back_forward") {
                const fresh = frame.cloneNode(false);
                fresh.removeAttribute("src");
                frame.replaceWith(fresh);
                frame = fresh;
            }
            bridge = createBridge();
            startHeartbeat();
            // A publish can retire the iframe's files after activation. A
            // cross-origin error page never sends the SDK hello.
            helloTimer = globalThis.setTimeout(() => {
                if (!exitRequested && bridge.state === "init") {
                    failLaunch();
                }
            }, GAME_HELLO_TIMEOUT_MS);
            frame.src = `${runtimeUrl}&s=${encodeURIComponent(created.sessionId)}`;
        } catch (error) {
            if (error.code === "E_GAME_UPDATED") {
                failLaunch();
                return;
            }
            showPlayerError(error.message);
        }
    }

    document.addEventListener("visibilitychange", () => {
        if (!bridge) {
            return;
        }
        if (activity && bridge.state === "active") {
            updateActivity(activity.paused);
        }
        if (document.visibilityState === "visible") {
            bridge.sendResume({});
        } else {
            bridge.sendPause({});
        }
    });

    function abandonActivation(pending) {
        pending.abandoned = true;
        if (pending.closing) {
            return;
        }
        pending.closing = true;
        void keepaliveClose(pending.id).then(confirmed => {
            pending.closing = false;
            if (confirmed && pendingActivation === pending) {
                pendingActivation = null;
            }
        });
    }

    function closeOnPageHide() {
        if (pendingActivation) {
            abandonActivation(pendingActivation);
            return;
        }
        if (!sessionId || sessionId === closedSession) {
            return;
        }
        // A submit in flight finishes the session itself; closing now would
        // race it and turn a valid result into E_SESSION_EXPIRED. Abandoned
        // sessions without a submit still get the best-effort close.
        if (submissionChains.get(sessionId)) {
            return;
        }
        const targetSession = sessionId;
        void keepaliveClose(targetSession).then(confirmed => {
            // Reload after a history restore fires pagehide again.
            if (confirmed && sessionId === targetSession) {
                closedSession = targetSession;
            }
        });
    }

    async function keepaliveClose(targetSession) {
        const url = `/api/v1/sessions/${targetSession}/close`;
        try {
            if (typeof fetch === "function") {
                const response = await fetch(url, {
                    method: "POST",
                    credentials: "same-origin",
                    headers: { "X-CSRFToken": csrf },
                    keepalive: true,
                });
                return response.status === 204;
            }
            if (typeof navigator.sendBeacon === "function") {
                navigator.sendBeacon(url, new URLSearchParams({ csrfmiddlewaretoken: csrf }));
            }
        } catch {
            /* Best effort. An unconfirmed close can be retried on pagehide. */
        }
        return false;
    }

    // Finish the current result and close before navigation. A keepalive
    // request on pagehide alone may never reach the server.
    document.addEventListener("click", (event) => {
        if (!sessionId || event.defaultPrevented || event.button !== 0 ||
            event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
            return;
        }
        const link = event.target.closest?.(".player-tools a.player-back, .player-tools a.player-catalog");
        if (!link || link.target || link.hasAttribute("download")) {
            return;
        }
        event.preventDefault();
        void exitSession(link.classList.contains("player-catalog") ? ".player-catalog" : ".player-back");
    });
    window.addEventListener("pagehide", closeOnPageHide);
    window.addEventListener("pageshow", (event) => {
        // pagehide may already have closed the session of a frozen document.
        if (event.persisted) {
            window.location.reload();
        }
    });

    void start();
}

// Keep the original iframe and its session alive during fullscreen transitions.
const shell = document.getElementById("player-shell");
const fullscreen = document.getElementById("player-fullscreen");
if (shell && fullscreen && document.fullscreenEnabled && shell.requestFullscreen) {
    const syncFullscreen = () => {
        const label = document.fullscreenElement === shell
            ? fullscreen.dataset.exit
            : fullscreen.dataset.enter;
        fullscreen.setAttribute("aria-label", label);
        fullscreen.title = label;
    };
    syncFullscreen();
    fullscreen.hidden = false;
    document.addEventListener("fullscreenchange", syncFullscreen);
    fullscreen.addEventListener("click", async () => {
        try {
            if (document.fullscreenElement === shell) {
                await document.exitFullscreen();
            } else {
                await shell.requestFullscreen();
            }
        } catch {
            // Embedded browsers may advertise support but deny the request.
            fullscreen.hidden = document.fullscreenElement !== shell;
        }
    });
}
