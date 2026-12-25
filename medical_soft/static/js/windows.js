// Une seule fenêtre pour toute l'application : confirmer, demander un motif, prévenir.
//
//   <form data-confirm="Supprimer ce modèle ?">        la question, avant l'envoi
//         data-confirm-text="Cette action est définitive."   l'explication
//         data-confirm-button="Supprimer"                    le bouton (sinon : le texte du bouton cliqué)
//         data-confirm-reason="Motif de l'annulation"        demande un motif, envoyé dans « reason »
//
// Se place sur un formulaire, un bouton d'envoi, ou un lien vers une page de confirmation (qui reste utilisée sans JavaScript).
// data-open="id" ouvre une autre fenêtre (<dialog class="window">), data-close ferme celle où il se trouve.
window.app = (function () {
    const box = document.getElementById('confirm-window');
    const part = name => document.getElementById(`confirm-${name}`);
    const yes = part('yes'), reasonBox = part('reason'), reason = part('reason-input');
    const agreed = new WeakSet();
    let answer = null;

    // Répond null si la personne annule, sinon le motif ('' quand aucun n'est demandé).
    function ask({title, text = '', button = 'Confirmer', danger = false, reason: label = ''}) {
        part('title').textContent = title;
        part('text').textContent = text;
        part('text').hidden = !text;
        yes.textContent = button;
        yes.className = `btn ${danger ? 'btn-danger' : 'btn-primary'}`;
        // « Annuler » à côté de « Annuler la facture » ne dirait pas lequel des deux ne fait rien.
        part('no').textContent = button.startsWith('Annuler') ? 'Ne pas annuler' : 'Annuler';
        reasonBox.hidden = !label;
        reasonBox.querySelector('label').textContent = label;
        reason.value = '';
        answer = null;
        box.showModal();
        // Une touche Entrée donnée trop vite ne doit rien supprimer.
        (label ? reason : danger ? part('no') : yes).focus();
        return new Promise(resolve => box.addEventListener('close', () => resolve(answer), {once: true}));
    }
    function accept() {
        if (!reasonBox.hidden) {
            reason.value = reason.value.trim();
            if (!reason.reportValidity()) return;
        }
        answer = reason.value;
        box.close();
    }
    yes.addEventListener('click', accept);
    reason.addEventListener('keydown', event => { if (event.key === 'Enter') { event.preventDefault(); accept(); } });

    const question = (source, button) => ask({
        title: source.dataset.confirm, text: source.dataset.confirmText, reason: source.dataset.confirmReason,
        button: source.dataset.confirmButton || button?.textContent.trim() || undefined,
        danger: /danger/.test((button || source).className)});

    function send(form, text, button) {
        if (text) {
            const field = form.querySelector('input[type=hidden][name=reason]') || form.appendChild(
                Object.assign(document.createElement('input'), {type: 'hidden', name: 'reason'}));
            field.value = text;
        }
        agreed.add(form);
        form.requestSubmit(button);
    }

    // Avant les autres scripts de la page : rien ne part tant que la personne n'a pas répondu.
    window.addEventListener('submit', async event => {
        const form = event.target, button = event.submitter;
        const source = [button, form].find(item => item && item.hasAttribute('data-confirm'));
        if (!source || agreed.has(form)) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        const text = await question(source, button);
        if (text !== null) send(form, text, button);
    }, true);

    window.addEventListener('click', async event => {
        const item = event.target.closest?.('a[data-confirm], [data-open], [data-close], button, [type=submit]');
        if (!item) return;
        if (item.matches('a[data-confirm]')) {
            if (event.ctrlKey || event.metaKey || event.shiftKey) return;
            event.preventDefault();
            const text = await question(item, item);
            if (text === null) return;
            const form = document.getElementById('confirm-link');
            form.setAttribute('action', item.href);
            send(form, text);
        } else if (item.dataset.open) document.getElementById(item.dataset.open).showModal();
        else if (item.hasAttribute('data-close')) item.closest('dialog').close();
        else if (item.form) agreed.delete(item.form); // un nouveau clic pose de nouveau la question
    }, true);

    // Un clic à côté de la fenêtre la ferme, sauf si elle contient une saisie.
    document.querySelectorAll('dialog.window').forEach(item => item.addEventListener('mousedown', event => {
        if (event.target === item && ![...item.querySelectorAll('input, textarea')].some(field => field.offsetParent && field.value)) item.close();
    }));

    // Un message en bas de l'écran, comme ceux du serveur.
    function notify(text, kind = 'warning') {
        const line = Object.assign(document.createElement('div'), {className: `alert alert-${kind} alert-dismissible`, textContent: text});
        line.setAttribute('role', 'alert');
        const close = Object.assign(document.createElement('button'), {type: 'button', className: 'btn-close', ariaLabel: 'Fermer'});
        close.addEventListener('click', () => line.remove());
        line.append(close);
        document.querySelector('.messages-container').append(line);
    }

    // La petite icône vient du style ; le titre le dit aussi en mots.
    document.querySelectorAll('a[target=_blank]:not([title])').forEach(link => { link.title = 'S\'ouvre dans un nouvel onglet'; });

    return {ask, notify};
})();
