"""Lecture d'un tableau CSV enregistré par Excel : séparateur, accents et titres variables."""
import csv
import io

from .allergies import normalize

MAX_BYTES = 20 * 1024 * 1024


class TableError(ValueError):
    """Message lisible par l'utilisateur."""


def _decode(content):
    if len(content) > MAX_BYTES:
        raise TableError("Le fichier dépasse 20 Mo.")
    if content[:2] == b'PK' or content[:4] == b'\xd0\xcf\x11\xe0':
        raise TableError("C'est un fichier Excel. Dans Excel : Enregistrer sous, puis « CSV UTF-8 ».")
    for encoding in ('utf-8-sig', 'cp1252'):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise TableError("Le fichier est illisible. Dans Excel : Enregistrer sous, puis « CSV UTF-8 ».")


def read_table(content, columns, required):
    """[(numéro de ligne, {colonne: texte}), …]

    columns = {nom: (titres acceptés, sans accents)}. Les lignes au-dessus des titres sont ignorées,
    et une colonne absente du fichier est absente du résultat.
    """
    text = _decode(content)
    for delimiter in ';,\t':
        rows = list(csv.reader(io.StringIO(text, newline=''), delimiter=delimiter))
        for start, row in enumerate(rows[:30]):
            titles = [normalize(cell) for cell in row]
            found = {}
            for name, accepted in columns.items():
                index = next((titles.index(title) for title in accepted if title in titles), None)
                if index is not None:
                    found[name] = index
            if all(name in found for name in required):
                return [
                    (number, {name: row[index].strip() if index < len(row) else '' for name, index in found.items()})
                    for number, row in enumerate(rows[start + 1:], start=start + 2) if any(cell.strip() for cell in row)]
    expected = ', '.join(columns[name][0] for name in required)
    raise TableError(f"Titres de colonnes introuvables. Il faut au moins : {expected}.")
