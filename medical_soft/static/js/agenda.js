// Agenda : déplacer un rendez-vous à la souris, ajouter en cliquant sur une heure libre.
(function () {
    const agenda = document.getElementById('agenda');
    if (!agenda) return;
    const token = document.currentScript.dataset.csrf;
    const errorBox = document.getElementById('agenda-error');
    const scale = Number(agenda.dataset.scale), first = Number(agenda.dataset.first);
    const hasHours = Boolean(agenda.dataset.scale);
    let moving = null, grabbedAt = 0;

    const clock = minutes => `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`;
    // Par pas de 5 minutes, sans sortir de la journée.
    const timeAt = (column, y) => clock(Math.min(1435, Math.max(0,
        first + Math.round((y - column.getBoundingClientRect().top) / scale / 5) * 5)));

    function fail(text) {
        errorBox.textContent = text;
        errorBox.hidden = false;
        errorBox.scrollIntoView({ block: 'nearest' });
    }

    function send(url, data) {
        const body = new FormData();
        Object.entries(data).forEach(([name, value]) => { if (value) body.append(name, value); });
        return fetch(url, { method: 'POST', body, headers: { 'X-CSRFToken': token }, credentials: 'same-origin' })
            .then(response => response.json())
            .then(answer => {
                if (answer.ok) return location.reload();
                if (answer.confirm) {
                    return app.ask({ title: 'Déplacer quand même ?', text: answer.confirm, button: 'Déplacer' })
                        .then(yes => yes === null ? undefined : send(url, { ...data, force: '1' }));
                }
                fail(answer.error || "Le rendez-vous n'a pas été déplacé.");
            })
            .catch(() => fail("Le rendez-vous n'a pas été déplacé. Vérifiez la connexion."));
    }

    // L'heure actuelle, dans la colonne du jour.
    function showNow() {
        const time = new Date(), top = (time.getHours() * 60 + time.getMinutes() - first) * scale;
        agenda.querySelectorAll('.agenda-now').forEach(line => line.remove());
        agenda.querySelectorAll(`.agenda-column[data-date="${agenda.dataset.today}"]`).forEach(column => {
            if (top < 0 || top > column.clientHeight) return;
            const line = document.createElement('div');
            line.className = 'agenda-now';
            line.style.top = `${top}px`;
            column.append(line);
        });
    }
    // Sur ordinateur la grille défile seule : elle s'ouvre sur l'heure actuelle.
    function openAtNow() {
        const line = agenda.querySelector('.agenda-now');
        if (line) agenda.parentElement.scrollTop = Math.max(0, line.offsetTop - 120);
    }
    if (hasHours) {
        showNow();
        openAtNow();
        setInterval(showNow, 60000);
    }

    agenda.addEventListener('dragstart', event => {
        const item = event.target.closest('[data-move]');
        if (!item) return;
        moving = item;
        grabbedAt = event.clientY - item.getBoundingClientRect().top;
        event.dataTransfer.effectAllowed = 'move';
        event.dataTransfer.setData('text/plain', item.dataset.move);
        item.classList.add('agenda-moving');
    });
    agenda.addEventListener('dragend', () => {
        if (moving) moving.classList.remove('agenda-moving');
        moving = null;
        agenda.querySelectorAll('.agenda-drop').forEach(column => column.classList.remove('agenda-drop'));
    });
    agenda.querySelectorAll('.agenda-column').forEach(column => {
        column.addEventListener('dragover', event => {
            if (!moving) return;
            event.preventDefault();
            column.classList.add('agenda-drop');
        });
        column.addEventListener('dragleave', event => {
            if (!column.contains(event.relatedTarget)) column.classList.remove('agenda-drop');
        });
        column.addEventListener('drop', event => {
            if (!moving) return;
            event.preventDefault();
            errorBox.hidden = true;
            send(moving.dataset.move, {
                date: column.dataset.date, start: hasHours ? timeAt(column, event.clientY - grabbedAt) : '',
                doctor: column.dataset.doctor, room: column.dataset.room,
            });
        });
        if (hasHours) column.addEventListener('click', event => {
            if (event.target.closest('a')) return;
            const query = new URLSearchParams({ date: column.dataset.date, start: timeAt(column, event.clientY) });
            if (column.dataset.doctor) query.set('doctor', column.dataset.doctor);
            if (column.dataset.room) query.set('room', column.dataset.room);
            location.href = `${agenda.dataset.add}?${query}`;
        });
    });
})();
