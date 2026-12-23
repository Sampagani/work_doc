"""Envoie provisoirement toutes les requêtes vers une autre base.

Les migrations qui remplissent des données n'indiquent pas de base : sans ce détour, préparer la base
d'une sauvegarde écrirait dans la vraie base du cabinet.
"""
from contextlib import contextmanager
from contextvars import ContextVar

_alias = ContextVar('temporary_database', default=None)


@contextmanager
def use_database(alias):
    token = _alias.set(alias)
    try:
        yield
    finally:
        _alias.reset(token)


class TemporaryRouter:
    def db_for_read(self, model, **hints):
        return _alias.get()

    def db_for_write(self, model, **hints):
        return _alias.get()
