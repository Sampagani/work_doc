// Propose les créneaux libres pour le médecin, le motif, la salle et la date choisis.
(function () {
    const form = document.getElementById('appointment-form'), box = document.getElementById('free-slots');
    const field = name => form.elements[name];
    let latest = 0;

    function refresh() {
        const request = ++latest, query = new URLSearchParams();
        ['date', 'doctor', 'kind', 'room'].forEach(name => { if (field(name) && field(name).value) query.set(name, field(name).value); });
        if (form.dataset.exclude) query.set('exclude', form.dataset.exclude);
        fetch(`${form.dataset.slots}?${query}`).then(response => response.json()).then(({ slots }) => {
            if (request !== latest) return;
            box.replaceChildren(...slots.map(slot => {
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'btn btn-sm btn-outline-success';
                button.textContent = slot.label;
                button.addEventListener('click', () => {
                    field('date').value = slot.date;
                    field('start_time').value = slot.start;
                    field('end_time').value = slot.end;
                });
                return button;
            }));
            if (!slots.length) box.textContent = 'Aucun créneau libre dans les 60 jours.';
        }).catch(() => { box.textContent = 'Les créneaux libres ne sont pas disponibles.'; });
    }

    ['date', 'doctor', 'kind', 'room'].forEach(name => { if (field(name)) field(name).addEventListener('change', refresh); });
    // La fin est calculée par le serveur à l'enregistrement : une ancienne valeur ne doit pas rester affichée.
    ['start_time', 'kind', 'doctor'].forEach(name => {
        if (field(name)) field(name).addEventListener('change', () => { field('end_time').value = ''; });
    });
    refresh();
})();
