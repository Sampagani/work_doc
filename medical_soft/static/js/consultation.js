// Page de consultation : parties dépliées, retour à la partie enregistrée, saisies jamais perdues.
(function () {
    const page = document.getElementById('consultation');
    const key = `consultation-${page.dataset.visit}`;
    const folds = [...page.querySelectorAll('details.fold')];
    const vitals = document.getElementById('vitals-form');
    const problem = document.getElementById('vitals-problem');

    // --- Les parties ouvertes le restent, et la page revient à l'endroit enregistré.
    const opened = JSON.parse(sessionStorage.getItem(key) || '[]');
    const place = page.dataset.open || location.hash.slice(1) || sessionStorage.getItem(`${key}-place`);
    sessionStorage.removeItem(`${key}-place`);
    folds.forEach(fold => {
        if (opened.includes(fold.id) || fold.id === place) fold.open = true;
        fold.addEventListener('toggle', () => sessionStorage.setItem(
            key, JSON.stringify(folds.filter(item => item.open).map(item => item.id))));
    });
    const target = place && document.getElementById(place);
    if (target && page.contains(target)) target.scrollIntoView();

    // --- Saisies pas encore enregistrées. L'examen a son brouillon ; les constantes partent avec tout autre enregistrement.
    const dirty = new Set();
    page.addEventListener('input', event => {
        const form = event.target.form;
        if (form && form.method === 'post' && form.id !== 'examination-form' && !('choice' in form.dataset)) dirty.add(form);
    });

    async function saveVitals() {
        const url = vitals.getAttribute('action'); // « vitals.action » serait le champ caché qui porte ce nom
        try {
            const response = await fetch(url, {method: 'POST', body: new FormData(vitals)});
            // Enregistré : le serveur renvoie vers cette page. Refusé : il répond sans renvoyer. Session finie : il renvoie ailleurs.
            return response.ok && response.redirected && new URL(response.url).pathname === url;
        } catch (error) {
            return false;
        }
    }
    document.addEventListener('submit', async event => {
        const form = event.target, button = event.submitter;
        if (form === vitals || !dirty.has(vitals)) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        if (await saveVitals()) {
            dirty.delete(vitals);
            form.requestSubmit(button);
        } else {
            problem.hidden = false;
            document.getElementById('vitals').scrollIntoView();
        }
    }, true);
    const leaving = form => {
        dirty.delete(form);
        const part = page.contains(form) && form.closest('.panel[id]');
        if (part) sessionStorage.setItem(`${key}-place`, part.id);
    };
    window.addEventListener('submit', event => { if (!event.defaultPrevented) leaving(event.target); });
    document.addEventListener('form-leaving', event => leaving(event.target)); // envoyé par examination.js
    window.addEventListener('beforeunload', event => { if (dirty.size) event.preventDefault(); });

    // --- Antécédents : enregistrés sans quitter la page
    const history = document.getElementById('medical-history-form');
    history.addEventListener('submit', async event => {
        event.preventDefault();
        const box = document.getElementById('history-message');
        const answer = document.createElement('div');
        const sent = new FormData(history);
        dirty.delete(history);
        try {
            const data = await (await fetch(history.action, {method: 'POST', body: sent})).json();
            answer.className = `alert alert-${data.success ? 'success' : 'danger'}`;
            answer.textContent = [data.message, ...Object.values(data.errors || {}).flat()].join(' ');
            if (!data.success) dirty.add(history);
        } catch (error) {
            dirty.add(history);
            answer.className = 'alert alert-danger';
            answer.textContent = "L'enregistrement a échoué. Vérifiez la connexion et recommencez.";
        }
        box.replaceChildren(answer);
    });

    // --- Une description par fichier choisi
    const upload = document.getElementById('file-upload');
    upload.addEventListener('change', () => {
        document.getElementById('description-inputs').replaceChildren(...[...upload.files].map(file => {
            const label = `Description de ${file.name}`;
            return Object.assign(document.createElement('input'), {
                type: 'text', name: 'file_descriptions', placeholder: label, ariaLabel: label, className: 'form-control mb-2'});
        }));
    });
})();
