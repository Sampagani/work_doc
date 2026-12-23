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
        button.classList.toggle('btn-warning', on);
        button.classList.toggle('btn-danger', !on);
        button.title = on ? 'Arrêter la dictée' : 'Dicter';
        button.innerHTML = `<i class="fas fa-microphone${on ? '-slash' : ''}"></i>`;
    };
    const stop = () => {
        if (active) show(active, false);
        active = null;
    };
    recognition.onresult = event => {
        const field = active && document.getElementById(active.dataset.target);
        if (field) field.value = [field.value.trim(), event.results[0][0].transcript].filter(Boolean).join(' ');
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
