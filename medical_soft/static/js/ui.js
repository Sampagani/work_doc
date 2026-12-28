// Onglets, menus des boutons et croix des messages.
//   <button data-tab role="tab" aria-controls="id">   montre la partie « id » et cache les autres
//   <button data-menu>Statut</button><ul class="dropdown-menu">…</ul>
//   <button data-dismiss>   retire le message où il se trouve
//   <form data-fold>   sur téléphone, un bouton « Filtrer » l'ouvre ; data-fold="open" : un filtre est déjà choisi
(function () {
    // Onglets
    function openTab(tab) {
        tab.closest('[role=tablist]').querySelectorAll('[data-tab]').forEach(other => {
            const panel = document.getElementById(other.getAttribute('aria-controls'));
            other.setAttribute('aria-selected', other === tab);
            other.tabIndex = other === tab ? 0 : -1;
            panel.hidden = other !== tab;
            if (other === tab) panel.dispatchEvent(new Event('tab-open')); // les courbes attendent d'être visibles
        });
    }
    document.querySelectorAll('[data-tab][aria-selected=false]').forEach(tab => { tab.tabIndex = -1; });

    // Filtres repliés sur téléphone. Sans ce script, ils restent visibles.
    document.querySelectorAll('form[data-fold]').forEach(form => {
        if (form.dataset.fold === 'open') return;
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'btn btn-outline-secondary fold-button';
        button.textContent = 'Filtrer';
        button.setAttribute('aria-controls', form.id);
        button.setAttribute('aria-expanded', 'false');
        form.classList.add('folded');
        form.before(button);
        button.addEventListener('click', () => {
            button.setAttribute('aria-expanded', String(!form.classList.toggle('folded')));
        });
    });

    // Menus. Celui d'une ligne de tableau sort du cadre du tableau : sa place est calculée à l'écran.
    let opened = null, openedAt = 0;
    const buttonOf = menu => menu.parentElement.querySelector('[data-menu]');
    function closeMenu(focus) {
        if (!opened) return;
        const button = buttonOf(opened);
        opened.classList.remove('show');
        opened.removeAttribute('style');
        button.setAttribute('aria-expanded', 'false');
        opened = null;
        if (focus) button.focus();
    }
    function openMenu(button) {
        const menu = button.parentElement.querySelector('.dropdown-menu');
        closeMenu();
        opened = menu;
        menu.classList.add('show');
        button.setAttribute('aria-expanded', 'true');
        const place = button.getBoundingClientRect(), width = menu.offsetWidth, height = menu.offsetHeight;
        openedAt = place.top;
        const below = place.bottom + 2, fits = below + height <= innerHeight - 8;
        Object.assign(menu.style, {
            position: 'fixed', right: 'auto', bottom: 'auto', margin: 0,
            left: `${Math.max(8, Math.min(place.right - width, innerWidth - width - 8))}px`,
            top: `${fits ? below : Math.max(8, place.top - height - 2)}px`,
        });
    }
    // La page défile : le bouton s'éloigne de son menu, on le ferme.
    window.addEventListener('scroll', () => {
        if (opened && Math.abs(buttonOf(opened).getBoundingClientRect().top - openedAt) > 4) closeMenu();
    }, true);
    window.addEventListener('resize', () => closeMenu());

    document.addEventListener('click', event => {
        const item = event.target.closest('[data-tab], [data-menu], [data-dismiss]');
        if (item?.hasAttribute('data-menu')) {
            const same = opened && buttonOf(opened) === item;
            if (same) closeMenu(); else openMenu(item);
            return;
        }
        if (opened && !opened.contains(event.target)) closeMenu();
        if (item?.hasAttribute('data-tab')) openTab(item);
        else if (item) item.closest('.alert').remove();
    });

    document.addEventListener('keydown', event => {
        const step = {ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1}[event.key];
        const next = (list, from) => list[(from + step + list.length) % list.length];
        if (opened && event.key === 'Escape') closeMenu(true);
        else if (opened && event.key === 'Tab') closeMenu();
        else if (step && event.target.matches('[data-tab]')) {
            const tabs = [...event.target.closest('[role=tablist]').querySelectorAll('[data-tab]')];
            const tab = next(tabs, tabs.indexOf(event.target));
            openTab(tab);
            tab.focus();
            event.preventDefault();
        } else if (['ArrowDown', 'ArrowUp'].includes(event.key) && (opened || event.target.matches?.('[data-menu]'))) {
            if (!opened) openMenu(event.target);
            const items = [...opened.querySelectorAll('.dropdown-item')], at = items.indexOf(document.activeElement);
            (at < 0 ? items[step > 0 ? 0 : items.length - 1] : next(items, at)).focus();
            event.preventDefault();
        }
    });
})();
