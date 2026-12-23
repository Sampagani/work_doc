// Dictée : un bouton « .record-button » écrit dans le champ nommé par data-target.
(() => {
    const buttons = document.querySelectorAll('.record-button');
    if (!('webkitSpeechRecognition' in window)) {
        buttons.forEach(button => {
            button.disabled = true;
            button.title = 'Dictée non disponible dans ce navigateur';
        });
        return;
    }
    const recognition = new webkitSpeechRecognition();
    recognition.lang = 'fr-FR';
    let active = null;

    const show = (button, on) => {
        button.classList.toggle('recording', on);
        button.title = on ? 'Arrêter la dictée' : 'Dicter';
        const icon = button.querySelector('i').classList;
        icon.toggle('fa-microphone', !on);
        icon.toggle('fa-microphone-slash', on);
    };
    const stop = () => {
        if (active) show(active, false);
        active = null;
    };
    recognition.onresult = event => {
        const field = active && document.getElementById(active.dataset.target);
        if (!field) return;
        field.value = [field.value.trim(), event.results[0][0].transcript].filter(Boolean).join(' ');
        field.dispatchEvent(new Event('input', {bubbles: true})); // le texte dicté est aussi gardé en brouillon
    };
    recognition.onend = stop;
    recognition.onerror = stop;
    buttons.forEach(button => button.addEventListener('click', () => {
        if (active) {  // une dictée à la fois
            recognition.stop();
            return;
        }
        active = button;
        show(button, true);
        recognition.start();
    }));
})();
