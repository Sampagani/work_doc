// Menu de gauche : parties à déplier, position gardée d'une page à l'autre, ouverture sur téléphone.
(function () {
    const sidebar = document.getElementById('sidebar'), scroll = document.getElementById('sidebar-scroll');
    const more = document.getElementById('phone-menu-more'), close = document.getElementById('sidebar-close');
    const KEY = 'sidebarScroll:' + (sidebar.querySelector('.menu-patient') ? 'patient' : 'main');

    // Les parties dépliées à la main le restent sur les autres pages, jusqu'à ce qu'on les replie.
    const OPENED = 'menuOpened';
    let opened = new Set();
    try { opened = new Set(JSON.parse(localStorage.getItem(OPENED)) || []); } catch { /* menu normal */ }

    function unfold(toggle, open) {
        toggle.setAttribute('aria-expanded', open);
        document.getElementById(toggle.getAttribute('aria-controls')).hidden = !open;
    }
    sidebar.querySelectorAll('.menu-toggle').forEach(toggle => {
        if (opened.has(toggle.getAttribute('aria-controls'))) unfold(toggle, true);
    });
    sidebar.addEventListener('click', function (event) {
        const toggle = event.target.closest('.menu-toggle');
        if (!toggle) return;
        const open = toggle.getAttribute('aria-expanded') !== 'true';
        unfold(toggle, open);
        opened[open ? 'add' : 'delete'](toggle.getAttribute('aria-controls'));
        try { localStorage.setItem(OPENED, JSON.stringify([...opened])); } catch { /* stockage refusé */ }
    });

    scroll.scrollTop = Number(sessionStorage.getItem(KEY)) || 0;
    window.addEventListener('pagehide', () => sessionStorage.setItem(KEY, scroll.scrollTop));

    const backdrop = document.createElement('div');
    backdrop.className = 'sidebar-backdrop';
    document.body.appendChild(backdrop);

    function show(open) {
        if (open === sidebar.classList.contains('show')) return;
        sidebar.classList.toggle('show', open);
        backdrop.classList.toggle('show', open);
        document.body.classList.toggle('sidebar-open', open);
        more.setAttribute('aria-expanded', open);
        (open ? close : more).focus();
    }
    more.addEventListener('click', () => show(true));
    close.addEventListener('click', () => show(false));
    backdrop.addEventListener('click', () => show(false));
    document.addEventListener('keydown', event => { if (event.key === 'Escape') show(false); });
    // Écran agrandi ou tourné : le menu redevient fixe.
    window.matchMedia('(min-width: 992px)').addEventListener('change', event => { if (event.matches) show(false); });
})();
