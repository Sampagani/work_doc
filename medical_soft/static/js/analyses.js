// Demande d'analyses : recherche, bilans groupés et résumé de la sélection.
(function () {
    const form = document.getElementById('order-form');
    if (!form) return;
    const boxes = [...form.querySelectorAll('input[name=medical_tests]')];
    const search = document.getElementById('test-search');
    const plain = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    const nameOf = box => box.closest('.form-check').querySelector('label').textContent.trim();

    function showSelection() {
        const names = boxes.filter(box => box.checked).map(nameOf);
        document.getElementById('selection').textContent =
            names.length ? `Sélection (${names.length}) : ${names.join(', ')}` : 'Rien de sélectionné.';
        form.querySelectorAll('.panel-button').forEach(button => {
            const tests = testsOf(button);
            const complete = tests.length > 0 && tests.every(box => box.checked);
            button.classList.toggle('btn-primary', complete);
            button.classList.toggle('btn-outline-primary', !complete);
        });
    }

    function testsOf(button) {
        const ids = button.dataset.tests.split(',');
        return boxes.filter(box => ids.includes(box.value));
    }

    form.querySelectorAll('.panel-button').forEach(button => button.addEventListener('click', () => {
        const tests = testsOf(button);
        const check = !tests.every(box => box.checked);
        tests.forEach(box => { box.checked = check; });
        showSelection();
    }));

    search.addEventListener('input', () => {
        const words = plain(search.value).split(/\s+/).filter(Boolean);
        let found = 0;
        form.querySelectorAll('.test-group').forEach(group => {
            let visible = 0;
            group.querySelectorAll('.test-choice').forEach(choice => {
                const matches = words.every(word => plain(choice.textContent).includes(word));
                choice.classList.toggle('hidden', !matches);
                visible += matches;
            });
            group.classList.toggle('hidden', !visible);
            found += visible;
        });
        document.getElementById('no-test').classList.toggle('hidden', found > 0);
    });
    // Entrée dans la recherche ne doit pas envoyer la demande.
    search.addEventListener('keydown', event => { if (event.key === 'Enter') event.preventDefault(); });
    boxes.forEach(box => box.addEventListener('change', showSelection));
    showSelection();
})();
