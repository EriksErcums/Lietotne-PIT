"""HMAC-SHA256 paraksts ziņojumiem ar ārējām sistēmām (PPA 4.4.).

Paraksts tiek aprēķināts no visiem ziņojuma laukiem, izņemot "signature",
kanoniskā JSON formā (atslēgas sakārtotas, bez atstarpēm). Tāda pati
funkcija ir imitācijā (/imitacija/imitacija.py).
"""
import hashlib
import hmac
import json

from config.config import Config


def kanonisks(dati: dict) -> bytes:
    return json.dumps(
        {k: v for k, v in dati.items() if k != "signature"},
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")


def parakstit(dati: dict) -> str:
    return hmac.new(Config.HMAC_ATSLEGA.encode("utf-8"), kanonisks(dati), hashlib.sha256).hexdigest()


def parbaudit(dati: dict) -> bool:
    paraksts = dati.get("signature")
    return isinstance(paraksts, str) and hmac.compare_digest(paraksts, parakstit(dati))
