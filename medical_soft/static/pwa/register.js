// Application installable : seulement en HTTPS ou sur localhost.
if ('serviceWorker' in navigator && window.isSecureContext) {
    navigator.serviceWorker.register(document.querySelector('script[data-worker]').dataset.worker);
}
