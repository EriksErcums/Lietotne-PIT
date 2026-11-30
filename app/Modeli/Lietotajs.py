"""Tabula "lietotaji" - pircēju un administratoru konti (PPA 20. tabula; P1, P9.3)."""
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Enum, String, func
from sqlalchemy.orm import Mapped, mapped_column

from .bazes import TABULAS_IESTATIJUMI, UINT, UTINYINT, Base

LOMA_PIRCEJS = "pircejs"
LOMA_ADMINISTRATORS = "administrators"


class Lietotajs(Base):
    __tablename__ = "lietotaji"
    __table_args__ = TABULAS_IESTATIJUMI

    id: Mapped[int] = mapped_column(UINT, primary_key=True, autoincrement=True)
    loma: Mapped[str] = mapped_column(
        Enum(LOMA_PIRCEJS, LOMA_ADMINISTRATORS, name="loma"), nullable=False
    )
    vards: Mapped[str] = mapped_column(String(30), nullable=False)
    uzvards: Mapped[str] = mapped_column(String(30), nullable=False)
    epasts: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    paroles_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    talrunis: Mapped[Optional[str]] = mapped_column(String(12))
    adrese_iela: Mapped[Optional[str]] = mapped_column(String(100))
    adrese_pilseta: Mapped[Optional[str]] = mapped_column(String(50))
    adrese_indekss: Mapped[Optional[str]] = mapped_column(String(7))
    piekrisana: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    statuss: Mapped[str] = mapped_column(
        Enum("aktivs", "blokets", name="lietotaja_statuss"), nullable=False, default="aktivs"
    )
    neveiksmigi_meginajumi: Mapped[int] = mapped_column(UTINYINT, nullable=False, default=0)
    blokets_lidz: Mapped[Optional[datetime]] = mapped_column(DateTime)
    jamaina_parole: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    izveidots: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )

    def publiskie_dati(self) -> dict:
        """Dati, ko drīkst atgriezt API atbildē (bez paroles jaucējkoda)."""
        return {
            "id": self.id,
            "loma": self.loma,
            "vards": self.vards,
            "uzvards": self.uzvards,
            "epasts": self.epasts,
            "talrunis": self.talrunis,
            "adrese_iela": self.adrese_iela,
            "adrese_pilseta": self.adrese_pilseta,
            "adrese_indekss": self.adrese_indekss,
            "jamaina_parole": bool(self.jamaina_parole),
        }

    def __repr__(self) -> str:
        return f"<Lietotajs id={self.id} loma={self.loma}>"
