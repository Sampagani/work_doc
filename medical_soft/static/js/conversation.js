// Affiche les messages dès leur arrivée, sans recharger la page (vérification toutes les 5 secondes).
(function () {
    const box = document.getElementById('message-container');
    let last = Number(box.dataset.last), busy = false;

    function check() {
        if (document.hidden || busy) return;  // un message n'est « lu » que si la page est regardée
        busy = true;
        fetch(`${box.dataset.new}?after=${last}`, { credentials: 'same-origin' })
            .then(response => (response.ok ? response.json() : Promise.reject()))
            .then(({ html, last: newest, read_until: read }) => {
                if (newest) {
                    const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
                    last = newest;
                    const empty = document.getElementById('no-message');
                    if (empty) empty.remove();
                    box.insertAdjacentHTML('beforeend', html);  // écrit et échappé par le serveur
                    if (atBottom) box.scrollTop = box.scrollHeight;
                }
                box.querySelectorAll('[data-mine]').forEach(item => {
                    const mark = item.querySelector('.fa-check');
                    if (mark && Number(item.dataset.message) <= read) {
                        mark.classList.replace('fa-check', 'fa-check-double');
                        mark.classList.add('text-info');
                        mark.title = 'Lu';
                    }
                });
            })
            .catch(() => {})
            .finally(() => { busy = false; });
    }
    setInterval(check, 5000);
    document.addEventListener('visibilitychange', check);
})();
