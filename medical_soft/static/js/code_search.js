// Recherche CIM-10. Chaque bloc [data-code-search] contient un champ texte, un champ « code » caché et une liste.
document.querySelectorAll('[data-code-search]').forEach(box => {
    const input = box.querySelector('input:not([type=hidden])');
    const hidden = box.querySelector('input[type=hidden][name=code]');
    const picked = box.querySelector('.picked-code');
    const results = box.querySelector('.picker-results');
    let timer, latest = 0;

    function setCode(code) {
        if (!hidden) return;
        hidden.value = code;
        if (picked) picked.textContent = code ? `Code CIM-10 : ${code}` : '';
    }
    if (hidden) setCode(hidden.value);

    input.addEventListener('input', () => {
        setCode(''); // le texte a changé : l'ancien code ne lui correspond plus
        clearTimeout(timer);
        const query = input.value.trim();
        const asked = ++latest;
        results.classList.add('d-none');
        if (query.length < 2) return;
        timer = setTimeout(async () => {
            let codes = null;
            try {
                const response = await fetch(`${box.dataset.codeSearch}?q=${encodeURIComponent(query)}`);
                if (response.ok) codes = await response.json();
            } catch (error) { /* message ci-dessous */ }
            if (asked !== latest) return;
            if (!codes || !codes.length) {
                results.textContent = codes ? 'Aucun code trouvé' : 'La recherche ne répond pas';
            } else {
                results.replaceChildren(...codes.map(item => {
                    const button = document.createElement('button');
                    button.type = 'button';
                    button.className = 'list-group-item list-group-item-action';
                    button.textContent = `${item.code} ${item.label}`;
                    button.addEventListener('click', () => {
                        results.classList.add('d-none');
                        input.value = hidden ? item.label : '';
                        setCode(item.code);
                        box.dispatchEvent(new CustomEvent('code-picked', {detail: item}));
                    });
                    return button;
                }));
            }
            results.classList.remove('d-none');
        }, 200);
    });
    input.addEventListener('keydown', event => {
        if (event.key !== 'Enter' || results.classList.contains('d-none')) return;
        event.preventDefault();
        results.querySelector('button')?.click();
    });
    document.addEventListener('click', event => { if (!box.contains(event.target)) results.classList.add('d-none'); });
});
