// Guarda tudo no aparelho para o app abrir sem internet.
// Ao atualizar o conteúdo, troque a versão abaixo para o celular baixar de novo.
const CACHE = 'estudo-oj-v3';
const FILES = [
  './',
  'index.html',
  'flashcards.html',
  'leiseca.html',
  'audios.html',
  'manifest.webmanifest',
  'icon-192.png',
  'icon-512.png',
  'icon-maskable-512.png',
  'apple-touch-icon.png'
];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  // os áudios (MP3 e listas) vêm sempre da internet; não ficam guardados no app
  if (new URL(e.request.url).pathname.includes('/audio/')) return;
  e.respondWith(
    caches.match(e.request, { ignoreSearch: true }).then(hit => hit || fetch(e.request))
  );
});
