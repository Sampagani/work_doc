// Page de connexion : heure du cabinet et bouton « Afficher » du mot de passe.
(function () {
    const panel = document.getElementById('clinic-day'), now = document.getElementById('clock-now');
    const start = Number(panel.dataset.start), end = Number(panel.dataset.end);
    const first = Number(panel.dataset.minutes), opened = Date.now();
    const password = document.getElementById('id_password'), show = document.getElementById('password-show');

    setInterval(function () {
        // L'heure vient du serveur : celle de l'ordinateur peut être fausse.
        const minutes = first + Math.floor((Date.now() - opened) / 60000);
        if (minutes >= 1440) { // un autre jour : la date et les horaires changent
            if (!document.querySelector('input:not([type=hidden]):focus') && !(password && password.value)) location.reload();
            return;
        }
        const place = (minutes / 60 - start) / (end - start);
        now.hidden = place < 0 || place > 1;
        now.style.top = place * 100 + '%';
        document.getElementById('clock-time').textContent =
            String(Math.floor(minutes / 60)).padStart(2, '0') + ':' + String(minutes % 60).padStart(2, '0');
    }, 10000);

    if (!show) return;
    show.hidden = false;
    show.addEventListener('click', function () {
        const visible = password.type === 'password';
        password.type = visible ? 'text' : 'password';
        show.textContent = visible ? 'Masquer' : 'Afficher';
        password.focus();
    });
    // Le navigateur ne doit pas retenir le mot de passe comme un texte ordinaire.
    password.form.addEventListener('submit', () => { password.type = 'password'; });
})();
