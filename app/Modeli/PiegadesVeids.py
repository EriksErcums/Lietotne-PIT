"""Tabula "piegades_veidi" - piegādes veidi un izmaksas (PPA 26. tabula; P9.2)."""
from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .bazes import TABULAS_IESTATIJUMI, UINT, Base
from .Piegadatajs import Piegadatajs


class PiegadesVeids(Base):
    __tablename__ = "piegades_veidi"
    __table_args__ = TABULAS_IESTATIJUMI

    id: Mapped[int] = mapped_column(UINT, primary_key=True, autoincrement=True)
    nosaukums: Mapped[str] = mapped_column(String(50), nullable=False)
    izmaksas: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)  # EUR ar PVN
    aktivs: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    piegadataja_id: Mapped[int] = mapped_column(
        UINT, ForeignKey("piegadataji.id", ondelete="RESTRICT"), nullable=False
    )

    piegadatajs: Mapped[Piegadatajs] = relationship()

    def dati(self) -> dict:
        return {
            "id": self.id,
            "nosaukums": self.nosaukums,
            "izmaksas": str(self.izmaksas),
            "aktivs": bool(self.aktivs),
        }
