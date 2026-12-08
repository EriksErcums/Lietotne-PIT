"""M5 "Apmaksa" - saskarne ar ārējo apmaksas sistēmu (PPA 2.2.5., 4.4. 37.-39. tabula).

Pakalpojuma sniedzēja maiņa skar tikai šo klasi (PPS 3.2.3.): pārējie moduļi
izsauc uzsakt() un atmaksat(). Maksājumu karšu dati Lietotnē nenonāk.
"""
import logging
from decimal import Decimal

import requests

from app.Adapteri.Paraksts import parakstit
from config.config import Config

log = logging.getLogger("lietotne.apmaksa")

METODES = {"karte": "card", "internetbanka": "bank"}


class ApmaksaNavPieejama(Exception):
    """Ārējā sistēma neatbild 10 s laikā vai atgriež kļūdu (P5.1 3. solis)."""


class ApmaksasAdapteris:
    @staticmethod
    def _sutit(cels: str, dati: dict) -> dict:
        dati = {**dati, "signature": parakstit(dati)}
        try:
            atbilde = requests.post(
                f"{Config.APMAKSAS_API_ADRESE.rstrip('/')}{cels}",
                json=dati, timeout=Config.AREJAS_SISTEMAS_TAIMAUTS,
            )
            atbilde.raise_for_status()
            return atbilde.json()
        except (requests.RequestException, ValueError) as kluda:
            log.warning("Apmaksas sistēma %s: %s", cels, kluda)
            raise ApmaksaNavPieejama(str(kluda)) from kluda

    @staticmethod
    def uzsakt(numurs: str, kopsumma: Decimal, veids: str) -> str:
        """P5.1: nosūta apmaksas pieprasījumu un atgriež apmaksas lapas URL (L09)."""
        atbilde = ApmaksasAdapteris._sutit("/payments", {
            "order_id": numurs,
            "amount": str(kopsumma),
            "currency": "EUR",
            "method": METODES.get(veids, "card"),
            "return_url": f"{Config.VEIKALA_PUBLISKA_ADRESE}/apmaksa/rezultats?numurs={numurs}",
            "notify_url": f"{Config.VEIKALA_PAZINOJUMU_ADRESE}/api/apmaksa/rezultats",
        })
        url = atbilde.get("payment_url")
        if not url:
            raise ApmaksaNavPieejama("atbildē nav payment_url")
        return url

    @staticmethod
    def atmaksat(arejais_id: str, summa: Decimal) -> str:
        """P4.2 4. solis: atmaksa. Atgriež atmaksas identifikatoru."""
        atbilde = ApmaksasAdapteris._sutit("/refunds", {"payment_id": arejais_id, "amount": str(summa)})
        if atbilde.get("status") != "success" or not atbilde.get("refund_id"):
            raise ApmaksaNavPieejama("atmaksa noraidīta")
        return atbilde["refund_id"]
