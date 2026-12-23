// Met à jour le compteur des messages toutes les 30 secondes, quand la page est regardée.
(function () {
    const url = document.currentScript.dataset.url, badges = document.querySelectorAll('[data-unread]');
    if (!badges.length) return;
    function check() {
        if (document.hidden) return;
        fetch(url, { credentials: 'same-origin' })
            .then(response => (response.ok ? response.json() : Promise.reject()))
            .then(({ unread }) => badges.forEach(badge => { badge.textContent = unread; badge.hidden = !unread; }))
            .catch(() => {});
    }
    setInterval(check, 30000);
    document.addEventListener('visibilitychange', check);
})();
