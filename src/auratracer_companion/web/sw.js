/* AuraTracer Companion Service Worker
 * - Versioned app-shell precache for fast offline shell loading.
 * - /api/* and /health are strictly network-only (never cached): private
 *   briefing, Q&A, memory export and sync responses must never land in CacheStorage.
 * - Static app shell uses cache-first with network fallback; navigations use
 *   network-first falling back to the cached shell.
 */
const CACHE_VERSION = 'companion-shell-v9-2';
const APP_SHELL = [
  '/',
  '/manifest.json',
  '/static/app.css?v=v9-2',
  '/static/app.js?v=v9-2',
  '/static/v9_logic.js?v=v9-2',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_VERSION)
      .then((cache) => cache.addAll(APP_SHELL))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys
          .filter((key) => key.startsWith('companion-shell-') && key !== CACHE_VERSION)
          .map((key) => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  );
});

function isPrivateOrDynamic(url) {
  return url.pathname.startsWith('/api/') || url.pathname === '/health' || url.pathname === '/docs' || url.pathname.startsWith('/openapi');
}

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Network-first for API / health / private dynamic endpoints.
  // Responses are NEVER written to CacheStorage (no private memory caching).
  if (isPrivateOrDynamic(url)) {
    event.respondWith(
      fetch(request).catch(() => new Response(
        JSON.stringify({
          detail: 'OFFLINE: network required. Private API responses are never cached by the service worker.',
        }),
        { status: 503, headers: { 'Content-Type': 'application/json; charset=utf-8' } }
      ))
    );
    return;
  }

  // Navigations: network-first, fall back to cached app shell.
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response && response.ok && response.type === 'basic') {
            const copy = response.clone();
            caches.open(CACHE_VERSION).then((cache) => cache.put('/', copy)).catch(() => {});
          }
          return response;
        })
        .catch(() => caches.match(request).then((hit) => hit || caches.match('/')))
    );
    return;
  }

  // Static JS/CSS: network-first so updated builds never get trapped behind stale SW caches.
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response && response.ok && response.type === 'basic') {
            const copy = response.clone();
            caches.open(CACHE_VERSION).then((cache) => cache.put(request, copy)).catch(() => {});
          }
          return response;
        })
        .catch(() => caches.match(request))
    );
    return;
  }

  // Other static assets (icons/manifest): cache-first with network fallback.
  event.respondWith(
    caches.match(request).then((cached) => {
      if (cached) return cached;
      return fetch(request).then((response) => {
        if (response && response.ok && response.type === 'basic') {
          const copy = response.clone();
          caches.open(CACHE_VERSION).then((cache) => cache.put(request, copy)).catch(() => {});
        }
        return response;
      });
    })
  );
});
