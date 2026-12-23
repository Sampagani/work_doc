// Courbes des constantes, des analyses et des scores. Rien ne vient d'Internet.
(function () {
    const colors = ['#1450a3', '#b45309', '#0f766e', '#7c3aed'];
    const read = id => {
        const element = document.getElementById(id);
        return element ? JSON.parse(element.textContent) : null;
    };

    function draw(container, id, labels, datasets, unit) {
        const column = document.createElement('div');
        column.className = container.classList.contains('row') ? 'col-md-6' : '';
        const canvas = document.createElement('canvas');
        canvas.id = id;
        canvas.width = 400;
        canvas.height = 200;
        const body = document.createElement('div');
        body.className = 'card-body';
        body.append(canvas);
        const card = document.createElement('div');
        card.className = 'card';
        card.append(body);
        column.append(card);
        container.append(column);
        new Chart(canvas.getContext('2d'), {
            type: 'line',
            data: { labels, datasets },
            options: { responsive: true, spanGaps: true, scales: { y: { title: { display: Boolean(unit), text: unit } } } },
        });
    }

    const line = (label, data, color, extra) => Object.assign(
        { label, data, borderColor: color, tension: 0.1, fill: false }, extra);
    const limit = (label, value, count) => line(label, Array(count).fill(value), 'rgba(110, 110, 110, .8)',
        { borderDash: [5, 5], pointRadius: 0, borderWidth: 1 });

    const vitals = [
        ['bloodPressureChart', 'blood_pressure', 'Tension', 'mmHg'], ['temperatureChart', 'temperature', 'Température', '°C'],
        ['heartRateChart', 'heart_rate', 'Fréquence cardiaque', 'bpm'], ['weightChart', 'weight', 'Poids', 'kg'],
        ['spo2Chart', 'spo2', 'SpO2', '%'], ['glycemiaChart', 'glycemia', 'Glycémie', 'g/L'],
        ['respiratoryChart', 'respiratory_rate', 'Fréquence respiratoire', '/min'], ['waistChart', 'waist', 'Tour de taille', 'cm'],
        ['painChart', 'pain', 'Douleur', '0 à 10'],
    ];

    function drawVitals(container, data) {
        vitals.forEach(([id, name, label, unit], index) => {
            const values = data[name];
            const known = name === 'blood_pressure' ? values.some(v => v.systolic !== null) : values.some(v => v !== null);
            const {only, without} = container.dataset;
            if (!known || without === name || (only && only !== name)) return;
            container.closest('section[hidden]')?.removeAttribute('hidden');
            draw(container, id, data.labels, name === 'blood_pressure' ? [
                line('Systolique', values.map(v => v.systolic), colors[0]),
                line('Diastolique', values.map(v => v.diastolic), colors[1]),
            ] : [line(label, values, colors[index % colors.length])], unit);
        });
    }

    function drawSeries(container, list, prefix) {
        list.forEach((series, index) => {
            const datasets = [line(series.name, series.values, colors[index % colors.length], { tension: 0 })];
            if (series.low !== null) datasets.push(limit('Limite basse', series.low, series.values.length));
            if (series.high !== null) datasets.push(limit('Limite haute', series.high, series.values.length));
            draw(container, `${prefix}-${index}`, series.labels, datasets, series.unit);
        });
    }

    // Un canevas caché a une taille nulle : on dessine quand son onglet s'ouvre.
    function whenVisible(container, callback) {
        const pane = container.closest('.tab-pane');
        const fold = container.closest('details');
        if (fold && !fold.open) return fold.addEventListener('toggle', callback, { once: true });
        if (!pane || pane.classList.contains('active')) return callback();
        const link = document.querySelector(`[data-bs-target="#${pane.id}"], a[href="#${pane.id}"]`);
        link.addEventListener('shown.bs.tab', callback, { once: true });
    }

    document.querySelectorAll('[data-charts]').forEach(container => {
        const name = container.dataset.charts;
        const data = read(name);
        if (!data) return;
        whenVisible(container, () => name === 'vitals-data' ? drawVitals(container, data) : drawSeries(container, data, name));
    });
})();
