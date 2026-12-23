// Lignes d'une ordonnance : ajout, modèles, total des prises, changements surlignés.
(function () {
    const rows = document.getElementById('prescription-items');
    const total = document.getElementById('id_form-TOTAL_FORMS');
    const emptyRow = document.getElementById('empty-item').innerHTML;
    const search = document.getElementById('medicine-search-input');
    const results = document.getElementById('medicine-results');
    const removed = document.getElementById('removed-items');
    const message = document.getElementById('form-message');
    const baseline = JSON.parse(document.getElementById('baseline-data').textContent);
    const templates = JSON.parse(document.getElementById('templates-data').textContent);
    const MOMENTS = ['morning', 'noon', 'evening', 'bedtime'];
    const NUMBERS = MOMENTS.concat('dosage');
    const COMPARED = NUMBERS.concat('form', 'frequency', 'quantity', 'instructions');

    const field = (row, name) => row.querySelector(`[name$="-${name}"]`);
    const allRows = () => [...rows.querySelectorAll('.item-form')];
    const comparable = (name, value) => NUMBERS.includes(name) ? (parseFloat(value) || 0) : (value || '').trim();

    function say(text) {
        message.textContent = text;
        message.classList.toggle('d-none', !text);
    }

    function reindex() {
        const list = allRows();
        list.forEach((row, index) => row.querySelectorAll('[name], [id], [for]').forEach(element => {
            for (const attribute of ['name', 'id', 'for']) {
                const value = element.getAttribute(attribute);
                if (value) element.setAttribute(attribute, value.replace(/form-(\d+|__prefix__)-/, `form-${index}-`));
            }
        }));
        total.value = list.length;
        document.getElementById('no-item').classList.toggle('d-none', list.length > 0);
    }

    // Le total est calculé dès qu'une prise est détaillée.
    function updateTotal(row) {
        const amounts = MOMENTS.map(name => parseFloat(field(row, name).value) || 0);
        const sum = amounts.reduce((a, b) => a + b, 0);
        const dosage = field(row, 'dosage');
        if (sum) dosage.value = Math.round(sum * 100) / 100;
        dosage.readOnly = sum > 0;
    }

    function highlight() {
        if (!baseline.length) return;
        const before = new Map(baseline.map(line => [line.medicine, line]));
        for (const row of allRows()) {
            const old = before.get(field(row, 'medicine').value);
            before.delete(field(row, 'medicine').value);
            let changed = false;
            for (const name of COMPARED) {
                const differs = Boolean(old) && comparable(name, old[name]) !== comparable(name, field(row, name).value);
                field(row, name).classList.toggle('field-changed', differs);
                changed = changed || differs;
            }
            const badge = row.querySelector('.change-badge');
            badge.textContent = !old ? 'Ajouté' : changed ? 'Modifié' : '';
            badge.className = 'change-badge badge ' + (!old ? 'bg-success' : 'bg-warning text-dark');
        }
        removed.replaceChildren(...[...before.values()].map(line => {
            const box = document.createElement('div');
            box.className = 'border border-danger rounded p-2 mb-2 d-flex align-items-center gap-2';
            const badge = document.createElement('span');
            badge.className = 'badge bg-danger';
            badge.textContent = 'Retiré';
            const name = document.createElement('del');
            name.textContent = line.medicine_search;
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'btn btn-sm btn-outline-secondary ms-auto';
            button.textContent = 'Remettre';
            button.addEventListener('click', () => addRow(line));
            box.append(badge, name, button);
            return box;
        }));
    }

    function showRow(row) {
        row.querySelector('.medicine-name').textContent = field(row, 'medicine_search').value;
        updateTotal(row);
    }

    // Renvoie false si le médicament est déjà dans l'ordonnance.
    function addRow(values) {
        if (allRows().some(row => field(row, 'medicine').value === String(values.medicine))) return false;
        const holder = document.createElement('div');
        holder.innerHTML = emptyRow;
        const row = holder.firstElementChild;
        rows.append(row);
        for (const [name, value] of Object.entries(values)) {
            const input = field(row, name);
            if (input) input.value = value;
        }
        reindex();
        showRow(row);
        highlight();
        return true;
    }

    rows.addEventListener('click', event => {
        const button = event.target.closest('.remove-item');
        if (!button) return;
        button.closest('.item-form').remove();
        reindex();
        highlight();
    });
    rows.addEventListener('input', event => {
        updateTotal(event.target.closest('.item-form'));
        highlight();
    });

    document.getElementById('add-template').addEventListener('click', () => {
        const lines = templates[document.getElementById('template-select').value];
        if (!lines) return say('Choisissez un modèle.');
        const skipped = lines.filter(line => !addRow(line)).map(line => line.medicine_search);
        say(skipped.length ? `Déjà dans l'ordonnance, non ajouté : ${skipped.join(', ')}.` : '');
    });

    document.getElementById('type_special')?.addEventListener('change', event =>
        document.getElementById('treatment-until').classList.toggle('d-none', !event.target.checked));

    let timer, latest = 0;
    search.addEventListener('input', () => {
        clearTimeout(timer);
        const query = search.value.trim();
        const asked = ++latest;
        results.classList.add('d-none');
        if (query.length < 2) return;
        timer = setTimeout(async () => {
            let medicines;
            try {
                const response = await fetch(`${search.dataset.url}?q=${encodeURIComponent(query)}`);
                if (!response.ok) throw new Error(response.status);
                medicines = await response.json();
            } catch (error) {
                return say('La recherche de médicaments ne répond pas.');
            }
            if (asked !== latest) return; // une recherche plus récente est en cours
            results.replaceChildren(...medicines.map(medicine => {
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'list-group-item list-group-item-action';
                button.textContent = [`${medicine.Nom} (${medicine.Dci || '-'})`, medicine.Dosage, medicine.Forme].filter(Boolean).join(', ');
                button.addEventListener('click', () => {
                    const added = addRow({medicine: String(medicine.id), medicine_search: medicine.Nom});
                    say(added ? '' : `« ${medicine.Nom} » est déjà dans l'ordonnance.`);
                    search.value = '';
                    results.classList.add('d-none');
                    if (added) field(allRows().at(-1), 'morning').focus();
                });
                return button;
            }));
            if (!medicines.length) results.textContent = 'Aucun résultat';
            results.classList.remove('d-none');
        }, 200);
    });
    search.addEventListener('keydown', event => {
        if (event.key !== 'Enter') return;
        event.preventDefault(); // Entrée choisit le premier résultat, sans envoyer l'ordonnance
        if (!results.classList.contains('d-none')) results.querySelector('button')?.click();
    });
    document.addEventListener('click', event => {
        if (!results.contains(event.target) && event.target !== search) results.classList.add('d-none');
    });

    allRows().forEach(showRow);
    highlight();
})();
