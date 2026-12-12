// Offline shell only. A rates request never returns a cached response as if live.
const CACHE='maco-fx-shell-10';
const FILES=['./','./index.html','./engine.mjs','./catalog.mjs','./commercial-quality.mjs','./geography.json','./commercial_quotes.json','./commercial_update_log.json','./discovery.json','./manifest.webmanifest','./icon.svg','./icon-192.png','./icon-512.png'];
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('maco-fx-shell-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(e.request.method!=='GET'||u.origin!==location.origin||u.pathname.endsWith('/rates.json'))return;if(e.request.mode==='navigate'){e.respondWith(fetch(e.request).catch(()=>caches.match('./index.html')));return}if(FILES.some(p=>new URL(p,self.registration.scope).pathname===u.pathname))e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)));});
