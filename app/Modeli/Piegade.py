"""Tabula "piegades" - piegādes dati un izsekošana (PPA 30. tabula; P6)."""
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .bazes import TABULAS_IESTATIJUMI, UINT, UTINYINT, Base


class Piegade(Base):
    __tablename__ = "piegades"
    __table_args__ = TABULAS_IESTATIJUMI

    id: Mapped[int] = mapped_column(UINT, primary_key=True, autoincrement=True)
    pasutijuma_id: Mapped[int] = mapped_column(
        UINT, ForeignKey("pasutijumi.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    piegadataja_id: Mapped[int] = mapped_column(
        UINT, ForeignKey("piegadataji.id", ondelete="RESTRICT"), nullable=False
    )
    izsekosanas_nr: Mapped[Optional[str]] = mapped_column(String(30), unique=True)
    statuss: Mapped[str] = mapped_column(
        Enum("pieprasita", "nosutita", "piegadata", "neizdevas", name="piegades_statuss"),
        nullable=False,
        default="pieprasita",
    )
    meginajumi: Mapped[int] = mapped_column(UTINYINT, nullable=False, default=0)
    atjaunots: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )

    pasutijums: Mapped["Pasutijums"] = relationship(back_populates="piegade")  # noqa: F821
