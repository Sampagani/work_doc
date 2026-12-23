// Met à jour la cloche des messages toutes les 30 secondes, quand la page est regardée.
(function () {
    const url = document.currentScript.dataset.url;
    const bell = document.getElementById('unread-bell'), badge = document.getElementById('unread-count');
    if (!bell || !badge) return;
    function check() {
        if (document.hidden) return;
        fetch(url, { credentials: 'same-origin' })
            .then(response => (response.ok ? response.json() : Promise.reject()))
            .then(({ unread }) => {
                ['text-danger', 'bell-animation'].forEach(name => bell.classList.toggle(name, unread > 0));
                bell.classList.toggle('text-white-50', !unread);
                badge.textContent = unread;
                badge.hidden = !unread;
            })
            .catch(() => {});
    }
    setInterval(check, 30000);
    document.addEventListener('visibilitychange', check);
})();
