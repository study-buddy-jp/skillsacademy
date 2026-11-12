const V="sa-v6", FILES=["./","index.html","app.js","style.css","catalog.json","details.json","icon-192.png","logo.png","favicon.png","icon-512.png","manifest.webmanifest"];
self.addEventListener("install",e=>{e.waitUntil(caches.open(V).then(c=>c.addAll(FILES)));self.skipWaiting();});
self.addEventListener("activate",e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==V).map(x=>caches.delete(x)))));self.clients.claim();});
self.addEventListener("fetch",e=>{
  const u=new URL(e.request.url);
  if(e.request.method!=="GET"||u.origin!==location.origin||!u.pathname.startsWith("/app/"))return; // never cache the API
  e.respondWith(fetch(e.request).then(r=>{const c=r.clone();caches.open(V).then(x=>x.put(e.request,c));return r;}).catch(()=>caches.match(e.request).then(m=>m||caches.match("index.html"))));
});
self.addEventListener("push", event => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch (_) {}
  const title = data.title || "Incoming Skills Academy call";
  const options = { body: data.body || "Someone is calling you.", icon: "./icon-192.png", badge: "./icon-192.png",
    tag: data.call_id ? "skills-call-" + data.call_id : "skills-call", renotify: true, requireInteraction: true,
    vibrate: [250, 120, 250, 120, 500],
    data: { url: data.url || "https://skillsacademy.streamlit.app", call_id: data.call_id || "" } };
  event.waitUntil(self.registration.showNotification(title, options));
});
self.addEventListener("notificationclick", event => {
  event.notification.close();
  const target = event.notification.data && event.notification.data.url || "https://skillsacademy.streamlit.app";
  event.waitUntil(clients.openWindow(target));
});
