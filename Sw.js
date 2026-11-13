/* Skills Academy Service Worker — push notifications + ringtone */
const CACHE = "sa-sw-v1";

// ── Push event: show notification even when app is closed ──────────
self.addEventListener("push", (event) => {
  let payload = {};
  try { payload = event.data ? event.data.json() : {}; } catch (e) {}

  const title   = payload.title   || "Skills Academy";
  const body    = payload.body    || "You have a new notification.";
  const tag     = payload.tag     || "sa-notif";
  const data    = payload.data    || {};
  const isCall  = payload.is_call || false;

  const opts = {
    body,
    icon:  "/static/icon-192.png",
    badge: "/static/icon-96.png",
    tag,
    data,
    requireInteraction: isCall,          // keep call notification on screen
    vibrate: isCall ? [200,100,200,100,200] : [200,100,200],
    actions: isCall
      ? [
          { action: "accept",  title: "✅ Accept" },
          { action: "decline", title: "❌ Decline" }
        ]
      : [],
  };

  event.waitUntil(
    Promise.all([
      self.registration.showNotification(title, opts),
      isCall ? _playRingtonePush(payload.call_id) : Promise.resolve(),
    ])
  );
});

// ── Notification click: open/focus the app ─────────────────────────
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const data   = event.notification.data || {};
  const action = event.action;

  if (action === "accept" && data.call_id) {
    // POST accept via fetch, then open app
    event.waitUntil(
      fetch("/community/calls/respond", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ call_id: data.call_id, decision: "accept" }),
      }).catch(() => {}).then(() => _focusOrOpen())
    );
  } else if (action === "decline" && data.call_id) {
    event.waitUntil(
      fetch("/community/calls/respond", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ call_id: data.call_id, decision: "decline" }),
      }).catch(() => {})
    );
  } else {
    event.waitUntil(_focusOrOpen());
  }
});

function _focusOrOpen() {
  return clients.matchAll({ type: "window", includeUncontrolled: true })
    .then((all) => {
      for (const c of all) {
        if (c.url && c.focus) return c.focus();
      }
      return clients.openWindow("/");
    });
}

// ── Ringtone via oscillator (no audio file needed) ─────────────────
// Plays in the SW scope when a call push arrives.
function _playRingtonePush(callId) {
  // Service workers cannot directly use AudioContext.
  // We post a message to any open client windows to ring there.
  return clients.matchAll({ type: "window", includeUncontrolled: true })
    .then((all) => {
      for (const c of all) {
        c.postMessage({ type: "SA_INCOMING_CALL", call_id: callId });
      }
    });
}

// ── Activate: take over all tabs immediately ───────────────────────
self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

// ── Install ────────────────────────────────────────────────────────
self.addEventListener("install", () => {
  self.skipWaiting();
});/* Skills Academy Service Worker — push notifications + ringtone */
const CACHE = "sa-sw-v1";

// ── Push event: show notification even when app is closed ──────────
self.addEventListener("push", (event) => {
  let payload = {};
  try { payload = event.data ? event.data.json() : {}; } catch (e) {}

  const title   = payload.title   || "Skills Academy";
  const body    = payload.body    || "You have a new notification.";
  const tag     = payload.tag     || "sa-notif";
  const data    = payload.data    || {};
  const isCall  = payload.is_call || false;

  const opts = {
    body,
    icon:  "/static/icon-192.png",
    badge: "/static/icon-96.png",
    tag,
    data,
    requireInteraction: isCall,          // keep call notification on screen
    vibrate: isCall ? [200,100,200,100,200] : [200,100,200],
    actions: isCall
      ? [
          { action: "accept",  title: "✅ Accept" },
          { action: "decline", title: "❌ Decline" }
        ]
      : [],
  };

  event.waitUntil(
    Promise.all([
      self.registration.showNotification(title, opts),
      isCall ? _playRingtonePush(payload.call_id) : Promise.resolve(),
    ])
  );
});

// ── Notification click: open/focus the app ─────────────────────────
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const data   = event.notification.data || {};
  const action = event.action;

  if (action === "accept" && data.call_id) {
    // POST accept via fetch, then open app
    event.waitUntil(
      fetch("/community/calls/respond", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ call_id: data.call_id, decision: "accept" }),
      }).catch(() => {}).then(() => _focusOrOpen())
    );
  } else if (action === "decline" && data.call_id) {
    event.waitUntil(
      fetch("/community/calls/respond", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ call_id: data.call_id, decision: "decline" }),
      }).catch(() => {})
    );
  } else {
    event.waitUntil(_focusOrOpen());
  }
});

function _focusOrOpen() {
  return clients.matchAll({ type: "window", includeUncontrolled: true })
    .then((all) => {
      for (const c of all) {
        if (c.url && c.focus) return c.focus();
      }
      return clients.openWindow("/");
    });
}

// ── Ringtone via oscillator (no audio file needed) ─────────────────
// Plays in the SW scope when a call push arrives.
function _playRingtonePush(callId) {
  // Service workers cannot directly use AudioContext.
  // We post a message to any open client windows to ring there.
  return clients.matchAll({ type: "window", includeUncontrolled: true })
    .then((all) => {
      for (const c of all) {
        c.postMessage({ type: "SA_INCOMING_CALL", call_id: callId });
      }
    });
}

// ── Activate: take over all tabs immediately ───────────────────────
self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

// ── Install ────────────────────────────────────────────────────────
self.addEventListener("install", () => {
  self.skipWaiting();
});
