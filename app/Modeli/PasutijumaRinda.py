"""Tabula "pasutijuma_rindas" - pasūtījuma preču saraksts (PPA 28. tabula; P4.1)."""
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .bazes import TABULAS_IESTATIJUMI, UINT, UTINYINT, Base
from .Prece import Prece


class PasutijumaRinda(Base):
    __tablename__ = "pasutijuma_rindas"
    __table_args__ = TABULAS_IESTATIJUMI

    id: Mapped[int] = mapped_column(UINT, primary_key=True, autoincrement=True)
    pasutijuma_id: Mapped[int] = mapped_column(
        UINT, ForeignKey("pasutijumi.id", ondelete="RESTRICT"), nullable=False
    )
    preces_id: Mapped[int] = mapped_column(
        UINT, ForeignKey("preces.id", ondelete="RESTRICT"), nullable=False
    )
    daudzums: Mapped[int] = mapped_column(UTINYINT, nullable=False)
    # cena un PVN likme pasūtīšanas brīdī - vēlākas cenu izmaiņas neietekmē pasūtījumu
    cena_bez_pvn: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    pvn_likme: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)

    pasutijums: Mapped["Pasutijums"] = relationship(back_populates="rindas")  # noqa: F821
    prece: Mapped[Prece] = relationship()

    def cenaArPvn(self) -> Decimal:
        return Prece.aprekinatCenuArPvn(self.cena_bez_pvn, self.pvn_likme)
