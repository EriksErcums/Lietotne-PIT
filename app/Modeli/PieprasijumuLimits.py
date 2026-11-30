"""Tabula "pieprasijumu_limiti" - fiksēta laika loga skaitītāji (PPA 33. tabula; K1)."""
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from .bazes import TABULAS_IESTATIJUMI, UINT, Base


class PieprasijumuLimits(Base):
    __tablename__ = "pieprasijumu_limiti"
    __table_args__ = TABULAS_IESTATIJUMI

    # darbība + klienta atslēga (IP vai e-pasta SHA-256)
    atslega: Mapped[str] = mapped_column(String(100), primary_key=True)
    loga_sakums: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    skaititajs: Mapped[int] = mapped_column(UINT, nullable=False, default=0)
