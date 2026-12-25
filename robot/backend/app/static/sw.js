const V="gat-shell-v75",SHELL=["./","index.html","app.js","app.css","swarm.js","swarm.css","floor.js","floor.css","dip.js","dip.css","reactor.js","reactor.css","dj.js","dj.css","dj_deck.js","dj_deck.css","fx.js","fx.css","viz.js","robo3d.js","robo3d.css","masa3d.js","masa3d.css","masa_sahne.js","vendor/three.min.js","manifest.json","icon-192.png","icon-512.png","login-bg.jpg","goril-b.jpg"];
self.addEventListener("install",e=>{e.waitUntil(caches.open(V).then(c=>c.addAll(SHELL)).catch(()=>{}));self.skipWaiting()});
self.addEventListener("activate",e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==V).map(x=>caches.delete(x)))).then(()=>self.clients.claim()))});
// Yalnız arayüz kabuğu önbelleğe alınır (ağ önce). /v1 API ve canlı veri ASLA önbelleğe alınmaz.
self.addEventListener("fetch",e=>{const u=new URL(e.request.url);if(e.request.method!=="GET"||u.origin!==location.origin||u.pathname.includes("/v1/"))return;
e.respondWith(fetch(e.request).then(r=>{const cp=r.clone();caches.open(V).then(c=>c.put(e.request,cp)).catch(()=>{});return r}).catch(()=>caches.match(e.request).then(m=>m||caches.match("index.html"))))});
