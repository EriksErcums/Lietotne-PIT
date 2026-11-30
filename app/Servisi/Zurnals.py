"""K3 "Žurnāls" (PPA 2.1.12.).

Zurnals.ierakstit(avots, objekta_tips, objekta_id, darbiba, detalas)

Ja padota SQLAlchemy sesija `s`, ieraksts tiek pievienots izsaucēja
transakcijai (piem., statusa maiņa un žurnāls tiek saglabāti kopā).
Citādi ieraksts tiek saglabāts atsevišķā transakcijā - tā tiek reģistrēti
arī neveiksmīgi mēģinājumi, kuru galvenā transakcija tiek atcelta.
"""
import logging
from typing import Optional

from flask import g, has_request_context
from sqlalchemy.orm import Session

from app.db import Sesija
from app.Modeli import ZurnalaIeraksts

log = logging.getLogger("lietotne.zurnals")


class Zurnals:
    @staticmethod
    def ierakstit(
        avots: str,
        objekta_tips: str,
        objekta_id: Optional[int],
        darbiba: str,
        detalas: Optional[str] = None,
        *,
        lietotaja_id: Optional[int] = None,
        ip_adrese: Optional[str] = None,
        s: Optional[Session] = None,
    ) -> None:
        if has_request_context():
            if lietotaja_id is None and g.get("lietotajs") is not None:
                lietotaja_id = g.lietotajs.id
            if ip_adrese is None:
                ip_adrese = g.get("klienta_ip")

        ieraksts = ZurnalaIeraksts(
            avots=avots,
            objekta_tips=objekta_tips[:30],
            objekta_id=objekta_id,
            darbiba=darbiba[:50],
            detalas=detalas[:255] if detalas else None,
            lietotaja_id=lietotaja_id,
            ip_adrese=ip_adrese,
        )
        if s is not None:
            s.add(ieraksts)
            return
        try:
            with Sesija.begin() as jauna:
                jauna.add(ieraksts)
        except Exception:  # žurnāla kļūda nedrīkst apturēt pamatdarbību
            log.exception("Neizdevās ierakstīt žurnālā: %s %s", objekta_tips, darbiba)
