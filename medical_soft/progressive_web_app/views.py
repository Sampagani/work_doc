"""Application installable sur le téléphone, la tablette ou le bureau."""
from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import cache_control

# Seuls les fichiers de présentation sont gardés sur l'appareil. Aucune page de patient ne l'est jamais.
WORKER = """
const CACHE = 'medical-soft-2', OFFLINE = '%(offline)s', STATIC = '%(static)s';
const FILES = [OFFLINE, '%(css)s', '%(tokens)s', '%(icon)s'];
self.addEventListener('install', event => {
    event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(FILES)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', event => {
    event.waitUntil(caches.keys()
        .then(names => Promise.all(names.filter(name => name !== CACHE).map(name => caches.delete(name))))
        .then(() => self.clients.claim()));
});
self.addEventListener('fetch', event => {
    const request = event.request, url = new URL(request.url);
    if (request.method !== 'GET' || url.origin !== self.location.origin) return;
    if (request.mode === 'navigate') {
        event.respondWith(fetch(request).catch(() => caches.match(OFFLINE)));
    } else if (url.pathname.startsWith(STATIC)) {
        event.respondWith(fetch(request).then(response => {
            if (response.ok) {
                const copy = response.clone();
                event.waitUntil(caches.open(CACHE).then(cache => cache.put(request, copy)));
            }
            return response;
        }).catch(() => caches.match(request).then(found => found || Response.error())));
    }
});
"""


@cache_control(max_age=3600)
def manifest(request):
    return JsonResponse({
        'id': '/', 'name': settings.PWA_APP_NAME, 'short_name': settings.PWA_APP_NAME, 'lang': 'fr',
        'start_url': reverse('home'), 'scope': '/', 'display': 'standalone',
        'theme_color': settings.PWA_APP_THEME_COLOR, 'background_color': '#ffffff',
        'icons': [{'src': static(f'pwa/icon-{size}.png'), 'sizes': f'{size}x{size}', 'type': 'image/png',
                   'purpose': purpose} for size in (192, 512) for purpose in ('any', 'maskable')],
    }, content_type='application/manifest+json')


@cache_control(no_cache=True)
def service_worker(request):
    return HttpResponse(WORKER % {
        'offline': reverse('offline'), 'static': settings.STATIC_URL,
        'css': static('css/app.css'), 'tokens': static('css/tokens.css'), 'icon': static('pwa/icon-192.png'),
    }, content_type='text/javascript; charset=utf-8')


def offline(request):
    return render(request, 'offline.html')
