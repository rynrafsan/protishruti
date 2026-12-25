"""Encrypted, tamper-evident, erasable record store.

Replaces plain `records/chain.json`. Three properties at once:

1. Encrypted at rest. Each record has its own random AES-256-GCM key; that key
   is wrapped with a master key that lives only in an environment variable.
   A stolen disk or backup shows ciphertext.
2. Tamper-evident. Every entry stores the SHA-256 of the previous entry, as
   the current chain does. The hash covers the ciphertext, so the chain can be
   verified without the master key.
3. Erasable. To honour a deletion request or the retention period, destroy the
   record's key ("crypto-shredding"). The ciphertext stays in the chain, so
   every later hash still verifies, but nobody can read the record again.

The store never keeps the access token: entries are indexed by SHA-256 of the
token, so a leaked file cannot be used to open /api/records/<token>.

    vault = RecordVault("records", master_key_from_env(), ttl_days=30)
    token = vault.add({"result": ..., "upload_sha256": [...]})   # give to user
    vault.get(token)        # dict, or None if unknown / erased / expired
    vault.erase(token)      # user asked to delete
    vault.purge_expired()   # call on startup and once a day
    vault.verify_chain()    # for /health

Generate the master key once and store it as RECORD_MASTER_KEY:
    python -c "import secrets,base64;print(base64.b64encode(secrets.token_bytes(32)).decode())"
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import pathlib
import secrets
import threading
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

GENESIS = "0" * 64


def master_key_from_env(name: str = "RECORD_MASTER_KEY") -> bytes:
    raw = os.environ.get(name, "")
    key = base64.b64decode(raw) if raw else b""
    if len(key) != 32:
        raise RuntimeError(f"{name} must be 32 random bytes, base64-encoded")
    return key


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def _unb64(s: str) -> bytes:
    return base64.b64decode(s)


class RecordVault:
    def __init__(self, directory: str | os.PathLike, master_key: bytes, ttl_days: float = 30):
        if len(master_key) != 32:
            raise ValueError("master key must be 32 bytes")
        self.dir = pathlib.Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.chain_path = self.dir / "chain.json"
        self.keys_path = self.dir / "keys.json"
        self.ttl = ttl_days * 86400
        self._master = AESGCM(master_key)
        self._lock = threading.Lock()

    # ---- storage helpers -------------------------------------------------
    def _load(self, path: pathlib.Path, default):
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))

    def _save(self, path: pathlib.Path, obj) -> None:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)  # atomic: a crash never leaves half a file

    @staticmethod
    def _id_hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    @staticmethod
    def _entry_hash(e: dict) -> str:
        material = "|".join([e["prev"], e["id"], str(e["created"]), str(e["expires"]), e["nonce"], e["ct"]])
        return hashlib.sha256(material.encode()).hexdigest()

    # ---- public API ------------------------------------------------------
    def add(self, payload: dict, now: float | None = None) -> str:
        now = time.time() if now is None else now
        token = secrets.token_urlsafe(24)          # 192 bits; not guessable
        rid = self._id_hash(token)
        data_key = AESGCM.generate_key(bit_length=256)
        nonce = os.urandom(12)
        ct = AESGCM(data_key).encrypt(nonce, json.dumps(payload, ensure_ascii=False).encode(), rid.encode())
        wrap_nonce = os.urandom(12)
        wrapped = self._master.encrypt(wrap_nonce, data_key, rid.encode())
        with self._lock:
            chain = self._load(self.chain_path, [])
            keys = self._load(self.keys_path, {})
            entry = {
                "id": rid, "created": int(now), "expires": int(now + self.ttl),
                "nonce": _b64(nonce), "ct": _b64(ct),
                "prev": chain[-1]["hash"] if chain else GENESIS,
            }
            entry["hash"] = self._entry_hash(entry)
            chain.append(entry)
            keys[rid] = {"n": _b64(wrap_nonce), "k": _b64(wrapped)}
            self._save(self.keys_path, keys)
            self._save(self.chain_path, chain)
        return token

    def get(self, token: str, now: float | None = None) -> dict | None:
        now = time.time() if now is None else now
        rid = self._id_hash(token)
        with self._lock:
            chain = self._load(self.chain_path, [])
            keys = self._load(self.keys_path, {})
        entry = next((e for e in chain if hmac.compare_digest(e["id"], rid)), None)
        wrapped = keys.get(rid)
        if entry is None or wrapped is None or entry["expires"] <= now:
            return None
        try:
            data_key = self._master.decrypt(_unb64(wrapped["n"]), _unb64(wrapped["k"]), rid.encode())
            plain = AESGCM(data_key).decrypt(_unb64(entry["nonce"]), _unb64(entry["ct"]), rid.encode())
        except InvalidTag:
            return None
        return json.loads(plain)

    def entry(self, token: str) -> dict | None:
        """The chain entry (hash, previous hash, dates); works without the master key."""
        rid = self._id_hash(token)
        with self._lock:
            return next((e for e in self._load(self.chain_path, []) if e["id"] == rid), None)

    def live_count(self) -> int:
        with self._lock:
            return len(self._load(self.keys_path, {}))

    def erase(self, token: str) -> bool:
        """Destroy the record's key. Returns True if a key was destroyed."""
        return self._erase_ids([self._id_hash(token)]) == 1

    def purge_expired(self, now: float | None = None) -> int:
        now = time.time() if now is None else now
        with self._lock:
            chain = self._load(self.chain_path, [])
        return self._erase_ids([e["id"] for e in chain if e["expires"] <= now])

    def _erase_ids(self, ids: list[str]) -> int:
        with self._lock:
            keys = self._load(self.keys_path, {})
            gone = [i for i in ids if i in keys]
            for i in gone:
                del keys[i]
            if gone:
                self._save(self.keys_path, keys)
        return len(gone)

    def verify_chain(self) -> bool:
        with self._lock:
            chain = self._load(self.chain_path, [])
        prev = GENESIS
        for e in chain:
            if e["prev"] != prev or e["hash"] != self._entry_hash(e):
                return False
            prev = e["hash"]
        return True

