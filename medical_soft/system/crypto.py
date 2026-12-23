"""Chiffrement des sauvegardes : AES-256-GCM, par morceaux, pour ne jamais tout charger en mémoire.

Fichier : MARQUE, sel (16), préfixe (7), puis des morceaux chiffrés. Chaque morceau porte son numéro et dit
s'il est le dernier : un morceau changé, déplacé ou manquant est refusé.
"""
import hashlib
import io
import os
import secrets
import struct

MAGIC = b'MSAUV1\n'
HEADER_SIZE = len(MAGIC) + 16 + 7
CHUNK = 1024 * 1024
TAG = 16
ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'  # sans 0, O, 1 ni I, faciles à confondre sur papier


class WrongKey(Exception):
    """Mauvaise clé, ou fichier abîmé."""


def new_key():
    """160 bits, à recopier sur papier : ABCD-EFGH-…"""
    return '-'.join(''.join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(8))


def clean_key(text):
    return ''.join(char for char in (text or '').upper() if char.isalnum())


def _cipher(key, salt):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(hashlib.scrypt(clean_key(key).encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32))


def _nonce(prefix, number, last):
    return prefix + struct.pack('>IB', number, last)


class EncryptingWriter(io.RawIOBase):
    def __init__(self, file, key):
        salt, self._prefix = os.urandom(16), os.urandom(7)
        self._header = MAGIC + salt + self._prefix
        self._file, self._cipher, self._buffer, self._number = file, _cipher(key, salt), bytearray(), 0
        file.write(self._header)

    def writable(self):
        return True

    def _emit(self, data, last):
        self._file.write(self._cipher.encrypt(_nonce(self._prefix, self._number, last), bytes(data), self._header))
        self._number += 1

    def write(self, data):
        self._buffer += data
        while len(self._buffer) > CHUNK:  # le dernier morceau attend finish()
            self._emit(self._buffer[:CHUNK], 0)
            del self._buffer[:CHUNK]
        return len(data)

    def finish(self):
        self._emit(self._buffer, 1)
        self._buffer = bytearray()


class DecryptingReader(io.RawIOBase):
    def __init__(self, file, key):
        self._header = file.read(HEADER_SIZE)
        if len(self._header) != HEADER_SIZE or not self._header.startswith(MAGIC):
            raise WrongKey("Ce fichier n'est pas une sauvegarde de l'application.")
        salt, self._prefix = self._header[len(MAGIC):len(MAGIC) + 16], self._header[-7:]
        self._file, self._cipher, self._buffer, self._number = file, _cipher(key, salt), b'', 0
        self._next, self._done = file.read(CHUNK + TAG), False

    def readable(self):
        return True

    def _fill(self):
        from cryptography.exceptions import InvalidTag
        current, self._next = self._next, self._file.read(CHUNK + TAG)
        self._done = not self._next
        try:
            self._buffer = self._cipher.decrypt(_nonce(self._prefix, self._number, self._done), current, self._header)
        except InvalidTag:
            raise WrongKey("Clé incorrecte, ou fichier de sauvegarde abîmé.") from None
        self._number += 1

    def readinto(self, target):
        while not self._buffer:
            if self._done:
                return 0
            self._fill()
        size = min(len(target), len(self._buffer))
        target[:size], self._buffer = self._buffer[:size], self._buffer[size:]
        return size

    def drain(self):
        """Lit la fin du fichier : prouve qu'aucun morceau ne manque."""
        while self.read(CHUNK):
            pass
