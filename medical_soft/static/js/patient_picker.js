// Recherche d'un patient : remplit le champ indiqué par data-target (liste ou champ caché).
document.querySelectorAll('[data-patient-picker]').forEach(box => {
    const input = box.querySelector('input[type=search]'), results = box.querySelector('.picker-results');
    const target = document.getElementById(box.dataset.target);
    let timer = null, latest = 0;

    function choose(patient) {
        if (target.tagName === 'SELECT' && ![...target.options].some(option => option.value === String(patient.id))) {
            target.add(new Option(patient.name, patient.id));
        }
        target.value = patient.id;
        input.value = patient.name;
        results.replaceChildren();
    }

    input.addEventListener('input', () => {
        clearTimeout(timer);
        const query = input.value.trim(), request = ++latest;
        if (target.type === 'hidden') target.value = '';  // le nom a changé : l'ancien choix ne vaut plus
        if (!query) { results.replaceChildren(); return; }
        timer = setTimeout(() => {
            fetch(`${box.dataset.patientPicker}?q=${encodeURIComponent(query)}`)
                .then(response => response.json())
                .then(patients => {
                    if (request !== latest) return;
                    results.replaceChildren(...patients.slice(0, 8).map(patient => {
                        const button = document.createElement('button');
                        button.type = 'button';
                        button.className = 'list-group-item list-group-item-action py-2';
                        button.textContent = `${patient.name}, ${patient.detail}`;
                        button.addEventListener('click', () => choose(patient));
                        return button;
                    }));
                    if (!patients.length) results.textContent = 'Aucun patient trouvé.';
                })
                .catch(() => { results.textContent = 'La recherche a échoué. Réessayez.'; });
        }, 250);
    });
    document.addEventListener('click', event => { if (!box.contains(event.target)) results.replaceChildren(); });
});
