"""La journée sur une ligne, dans l'accueil : horaires du cabinet, rendez-vous et heure actuelle."""
from dashboard.models import ClinicSettings

ROWS = 3  # rendez-vous à la même heure ; au-delà, ils se superposent sur la dernière ligne


def _minutes(moment):
    return moment.hour * 60 + moment.minute


def day_strip(appointments, now):
    """Places en %, écrites en texte : en français un nombre aurait une virgule, que le style ne comprend pas."""
    if not appointments:
        return None
    clinic = ClinicSettings.load()
    opening, closing = _minutes(clinic.opening_time), _minutes(clinic.closing_time)
    first = min(opening, *(_minutes(item.start_time) for item in appointments)) // 60
    last = -(-max(closing, *(_minutes(item.end_time) for item in appointments)) // 60)
    total = (last - first) * 60

    def percent(minutes):
        return f'{minutes * 100 / total:.2f}'

    free_at, blocks = [], []
    for item in appointments:
        start, end = _minutes(item.start_time), _minutes(item.end_time)
        row = next((index for index, free in enumerate(free_at) if free <= start), len(free_at))
        if row < ROWS:
            free_at[row:row + 1] = [end]
        else:
            row = ROWS - 1
            free_at[row] = max(free_at[row], end)
        blocks.append({'appointment': item, 'row': row + 1, 'left': percent(start - first * 60), 'width': percent(end - start)})
    step = 1 if last - first <= 12 else 2
    current = _minutes(now) - first * 60
    return {
        'blocks': blocks, 'rows': max(1, len(free_at)),
        'hours': [{'left': percent((hour - first) * 60), 'label': f'{hour} h'} for hour in range(first, last, step)],
        'open_left': percent(opening - first * 60), 'open_width': percent(closing - opening),
        'now_left': percent(current) if 0 <= current <= total else None, 'now': f'{now:%H:%M}',
    }
