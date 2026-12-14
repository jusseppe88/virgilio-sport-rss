// Network-first for the app page and guide data; cached copies serve offline use.
const CACHE = 'sport-tv-v2';
const SHELL = [
  './home.html',
  './manifest.webmanifest',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/icon-maskable-512.png',
  './icons/apple-touch-icon.png',
];
const NETWORK_FIRST = ['home.html', 'tables.html'];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE)
      .then(cache => Promise.all(SHELL.map(url => cache.add(url).catch(() => {}))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  const file = url.pathname.split('/').pop();

  if (NETWORK_FIRST.includes(file)) {
    // Cache key drops the ?v= cache-buster so one copy per page is kept.
    const key = new URL(url.pathname, url.origin).href;
    event.respondWith(
      fetch(req)
        .then(res => {
          if (res.ok) {
            const copy = res.clone();
            caches.open(CACHE).then(cache => cache.put(key, copy));
          }
          return res;
        })
        .catch(() => caches.match(key).then(hit => hit || Response.error()))
    );
    return;
  }

  if (url.pathname.includes('/logos/') && file.endsWith('.png')) {
    event.respondWith(caches.match(req).then(hit => hit || fetch(req).then(res => {
      if (res.ok) {
        const copy = res.clone();
        caches.open(CACHE).then(cache => cache.put(req, copy));
      }
      return res;
    })));
    return;
  }
  if (SHELL.some(path => url.pathname.endsWith(path.slice(1)))) {
    event.respondWith(caches.match(req).then(hit => hit || fetch(req)));
  }
});
