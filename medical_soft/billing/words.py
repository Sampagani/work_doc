"""Montant écrit en toutes lettres, comme sur une facture."""
UNITS = ('zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize '
         'dix-sept dix-huit dix-neuf').split()
TENS = {20: 'vingt', 30: 'trente', 40: 'quarante', 50: 'cinquante', 60: 'soixante', 80: 'quatre-vingt'}


def _below_hundred(n):
    if n < 20:
        return UNITS[n]
    ten = n // 10 * 10
    if ten in (70, 90):
        ten -= 10
    rest = n - ten
    if not rest:
        return 'quatre-vingts' if ten == 80 else TENS[ten]
    link = ' et ' if rest in (1, 11) and ten != 80 else '-'
    return f"{TENS[ten]}{link}{UNITS[rest]}"


def _below_thousand(n, final=True):
    hundreds, rest = divmod(n, 100)
    parts = []
    if hundreds:
        plural = 's' if hundreds > 1 and not rest and final else ''
        parts.append('cent' if hundreds == 1 else f"{UNITS[hundreds]} cent{plural}")
    if rest or not hundreds:
        text = _below_hundred(rest)
        parts.append('quatre-vingt' if text == 'quatre-vingts' and not final else text)
    return ' '.join(parts)


def number_words(n):
    parts = []
    for size, name in ((10**9, 'milliard'), (10**6, 'million')):
        count, n = divmod(n, size)
        if count:
            parts.append(f"{_below_thousand(count)} {name}{'s' if count > 1 else ''}")
    thousands, n = divmod(n, 1000)
    if thousands:
        parts.append('mille' if thousands == 1 else f"{_below_thousand(thousands, final=False)} mille")
    if n or not parts:
        parts.append(_below_thousand(n))
    return ' '.join(parts)


def amount_words(amount):
    """1250.50 → « mille deux cent cinquante dinars et cinquante centimes »"""
    dinars, cents = divmod(int(abs(amount) * 100), 100)
    link = 'de ' if dinars and not dinars % 10**6 else ''
    text = f"{number_words(dinars)} {link}dinar{'s' if dinars > 1 else ''}"
    return f"{text} et {number_words(cents)} centime{'s' if cents > 1 else ''}" if cents else text
