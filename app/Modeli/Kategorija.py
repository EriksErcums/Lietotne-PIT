"""Tabula "kategorijas" - preču kategorijas (PPA 22. tabula; P9.1)."""
from typing import Optional

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .bazes import TABULAS_IESTATIJUMI, UINT, USMALLINT, Base


class Kategorija(Base):
    __tablename__ = "kategorijas"
    __table_args__ = TABULAS_IESTATIJUMI

    id: Mapped[int] = mapped_column(UINT, primary_key=True, autoincrement=True)
    nosaukums: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    virskategorijas_id: Mapped[Optional[int]] = mapped_column(
        UINT, ForeignKey("kategorijas.id", ondelete="RESTRICT")
    )
    kartas_nr: Mapped[int] = mapped_column(USMALLINT, nullable=False, default=1)

    virskategorija: Mapped[Optional["Kategorija"]] = relationship(
        remote_side="Kategorija.id", back_populates="apakskategorijas"
    )
    apakskategorijas: Mapped[list["Kategorija"]] = relationship(
        back_populates="virskategorija", order_by="Kategorija.kartas_nr"
    )
    preces: Mapped[list["Prece"]] = relationship(back_populates="kategorija")  # noqa: F821

    def dati(self) -> dict:
        return {
            "id": self.id,
            "nosaukums": self.nosaukums,
            "virskategorijas_id": self.virskategorijas_id,
            "kartas_nr": self.kartas_nr,
        }
