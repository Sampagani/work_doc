// Examen : diagnostics codés, phrases, modèles et brouillon automatique.
(function () {
    const form = document.getElementById('examination-form');
    const status = document.getElementById('draft-status');
    const chips = document.getElementById('diagnosis-codes');
    let timer, dirty = false, submitting = false;

    // --- Brouillon
    async function saveDraft() {
        clearTimeout(timer);
        if (!dirty || submitting) return;
        dirty = false;
        try {
            const response = await fetch(form.dataset.draftUrl, {method: 'POST', body: new FormData(form), keepalive: true});
            // Session expirée : la page de connexion répond « ok », ce n'est pas un enregistrement.
            if (!response.ok || response.redirected) throw new Error(response.status);
            status.textContent = 'Brouillon gardé à ' + new Date().toLocaleTimeString('fr-FR', {hour: '2-digit', minute: '2-digit'});
        } catch (error) {
            dirty = true;
            status.textContent = 'Brouillon non gardé : enregistrez l\'examen';
            timer = setTimeout(saveDraft, 15000);
        }
    }
    function touched() {
        dirty = true;
        status.textContent = 'Modifié…';
        clearTimeout(timer);
        timer = setTimeout(saveDraft, 1500);
    }
    form.addEventListener('input', event => { if (event.target.name && event.target.name !== 'code') touched(); });
    form.addEventListener('submit', () => { submitting = true; clearTimeout(timer); });
    window.addEventListener('pagehide', saveDraft);
    // Les autres boutons de la page (Terminer, Reprendre…) attendent que la dernière frappe soit gardée.
    document.addEventListener('submit', async event => {
        const other = event.target;
        if (other === form || event.defaultPrevented) return;
        if (other.querySelector('[name=discard]')) { submitting = true; return; }
        if (!dirty) return;
        event.preventDefault();
        await saveDraft();
        if (dirty) alert('Enregistrez d\'abord l\'examen : le brouillon n\'a pas pu être gardé.');
        else {
            other.dispatchEvent(new CustomEvent('form-leaving', {bubbles: true}));
            other.submit();
        }
    });

    function append(textarea, text) {
        const current = textarea.value.trimEnd();
        textarea.value = current ? `${current}\n${text}` : text;
        touched();
    }

    // --- Diagnostics codés
    function addCode(item) {
        if ([...chips.querySelectorAll('input')].some(input => input.value === item.code)) return;
        const chip = document.createElement('span');
        chip.className = 'badge bg-light text-dark border d-inline-flex align-items-center gap-1 text-wrap text-start';
        chip.append(`${item.code} ${item.label}`);
        const input = Object.assign(document.createElement('input'), {type: 'hidden', name: 'diagnosis_code', value: item.code});
        const button = Object.assign(document.createElement('button'), {type: 'button', className: 'btn-close', ariaLabel: `Retirer ${item.code}`});
        button.addEventListener('click', () => { chip.remove(); touched(); });
        chip.append(input, button);
        chips.append(chip);
    }
    JSON.parse(document.getElementById('diagnoses-data').textContent).forEach(addCode);
    document.getElementById('diagnosis-search').addEventListener('code-picked', event => { addCode(event.detail); touched(); });

    // --- Modèles
    const templates = JSON.parse(document.getElementById('consultation-templates').textContent);
    document.getElementById('use-template').addEventListener('click', () => {
        const template = templates[document.getElementById('exam-template').value];
        if (!template) return;
        for (const name of ['chief_complaint', 'physical_examination', 'clinical_notes', 'diagnosis']) {
            if (template[name]) append(form.elements[name], template[name]);
        }
    });

    // --- Phrases
    const LABELS = {
        diabete: 'Diabète', thyroide: 'Thyroïde', signes_vitaux: 'Signes vitaux', examen_cutane: 'Examen cutané',
        examen_tete_cou: 'Examen tête et cou', notes_diabete: 'Notes diabète', notes_thyroide: 'Notes thyroïde',
        notes_maladies_systeme: 'Notes maladies de système', diagnostics_nephrologiques: 'Diagnostics néphrologiques',
        diagnostics_hematologiques: 'Diagnostics hématologiques',
    };
    const modal = new bootstrap.Modal(document.getElementById('phrases-modal'));
    const list = document.getElementById('phrases-list');
    const search = document.getElementById('phrases-search');
    const plain = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    let target, phrases = {};

    function showPhrases() {
        const words = plain(search.value).split(/\s+/).filter(Boolean);
        list.replaceChildren();
        for (const [category, texts] of Object.entries(phrases)) {
            const found = texts.filter(text => words.every(word => plain(text).includes(word)));
            if (!found.length) continue;
            const title = document.createElement('h6');
            const name = category.replaceAll('_', ' ');
            title.textContent = LABELS[category] || name[0].toUpperCase() + name.slice(1);
            const group = document.createElement('div');
            group.className = 'd-flex flex-wrap gap-2 mb-3';
            group.append(...found.map(text => {
                const button = Object.assign(document.createElement('button'), {
                    type: 'button', className: 'btn btn-sm btn-outline-secondary text-start', textContent: text});
                button.addEventListener('click', () => {
                    append(target, text);
                    button.className = 'btn btn-sm btn-primary text-start';
                });
                return button;
            }));
            list.append(title, group);
        }
        if (!list.children.length) list.textContent = 'Aucune phrase trouvée.';
    }
    search.addEventListener('input', showPhrases);
    document.querySelectorAll('.phrases-button').forEach(button => button.addEventListener('click', async () => {
        target = document.getElementById(button.dataset.target);
        search.value = '';
        phrases = {};
        list.textContent = 'Chargement…';
        modal.show();
        try {
            phrases = await (await fetch(button.dataset.phrases)).json();
            showPhrases();
        } catch (error) {
            list.textContent = 'Les phrases ne se chargent pas.';
        }
    }));

    if (form.dataset.dirty) touched();
})();
