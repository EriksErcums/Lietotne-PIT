"""Tabula "zurnals" - auditācijas žurnāls (PPA 31. tabula; PPS 3.2.2.)."""
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from .bazes import TABULAS_IESTATIJUMI, UBIGINT, UINT, Base

AVOTI = ("pircejs", "administrators", "sistema", "apmaksa", "piegadatajs")


class ZurnalaIeraksts(Base):
    __tablename__ = "zurnals"
    __table_args__ = TABULAS_IESTATIJUMI

    id: Mapped[int] = mapped_column(UBIGINT, primary_key=True, autoincrement=True)
    laiks: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, index=True, server_default=func.current_timestamp()
    )
    # SET NULL: dzēšot pircēja kontu (P1.4), žurnāla ieraksti paliek bez personas saites
    lietotaja_id: Mapped[Optional[int]] = mapped_column(
        UINT, ForeignKey("lietotaji.id", ondelete="SET NULL")
    )
    avots: Mapped[str] = mapped_column(Enum(*AVOTI, name="zurnala_avots"), nullable=False)
    objekta_tips: Mapped[str] = mapped_column(String(30), nullable=False)
    objekta_id: Mapped[Optional[int]] = mapped_column(UINT)
    darbiba: Mapped[str] = mapped_column(String(50), nullable=False)
    detalas: Mapped[Optional[str]] = mapped_column(String(255))
    ip_adrese: Mapped[Optional[str]] = mapped_column(String(45))
