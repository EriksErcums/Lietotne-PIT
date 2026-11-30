"""Tabula "konfiguracija" - sistēmas parametri (PPA 32. tabula; PPS 3.2.3.)."""
import time
from typing import Optional

from sqlalchemy import String, select
from sqlalchemy.orm import Mapped, mapped_column

from .bazes import TABULAS_IESTATIJUMI, Base

_KESATAS_SEKUNDES = 30
_kesa: dict[str, tuple[float, Optional[str]]] = {}


class Konfiguracija(Base):
    __tablename__ = "konfiguracija"
    __table_args__ = TABULAS_IESTATIJUMI

    atslega: Mapped[str] = mapped_column(String(50), primary_key=True)
    vertiba: Mapped[str] = mapped_column(String(255), nullable=False)
    apraksts: Mapped[Optional[str]] = mapped_column(String(255))

    @staticmethod
    def iegut(atslega: str, noklusejums: Optional[str] = None) -> Optional[str]:
        """Nolasa parametru ar īsu procesa kešu (30 s), lai katrs pieprasījums
        nenoslogotu DB. Izmaiņas tabulā stājas spēkā ne vēlāk kā pēc 30 s."""
        tagad = time.monotonic()
        ieraksts = _kesa.get(atslega)
        if ieraksts and tagad - ieraksts[0] < _KESATAS_SEKUNDES:
            vertiba = ieraksts[1]
        else:
            from app.db import Sesija

            with Sesija() as s:
                vertiba = s.scalar(
                    select(Konfiguracija.vertiba).where(Konfiguracija.atslega == atslega)
                )
            _kesa[atslega] = (tagad, vertiba)
        return vertiba if vertiba is not None else noklusejums

    @staticmethod
    def iegutInt(atslega: str, noklusejums: int) -> int:
        try:
            return int(Konfiguracija.iegut(atslega, str(noklusejums)))
        except (TypeError, ValueError):
            return noklusejums
