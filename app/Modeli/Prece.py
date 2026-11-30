"""Tabula "preces" - preču katalogs (PPA 23. tabula; P2, P7)."""
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from sqlalchemy import Enum, ForeignKey, Numeric, String, update
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from .bazes import TABULAS_IESTATIJUMI, UINT, Base

SIMTDALA = Decimal("0.01")


def noapalot(summa: Decimal) -> Decimal:
    """Vienota noapaļošana līdz 0,01 EUR visās sistēmas daļās (PPS 3.2.5.)."""
    return Decimal(summa).quantize(SIMTDALA, rounding=ROUND_HALF_UP)


class Prece(Base):
    __tablename__ = "preces"
    __table_args__ = TABULAS_IESTATIJUMI

    id: Mapped[int] = mapped_column(UINT, primary_key=True, autoincrement=True)
    kods: Mapped[str] = mapped_column(String(15), nullable=False, unique=True)
    nosaukums: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    kategorijas_id: Mapped[int] = mapped_column(
        UINT, ForeignKey("kategorijas.id", ondelete="RESTRICT"), nullable=False
    )
    apraksts: Mapped[Optional[str]] = mapped_column(String(2000))
    cena_bez_pvn: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    pvn_likme: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    atlikums: Mapped[int] = mapped_column(UINT, nullable=False, default=0)
    rezervets: Mapped[int] = mapped_column(UINT, nullable=False, default=0)
    attels: Mapped[Optional[str]] = mapped_column(String(255))
    pieejams: Mapped[str] = mapped_column(
        Enum("Jā", "Nē", name="pieejams"), nullable=False, default="Jā"
    )

    kategorija: Mapped["Kategorija"] = relationship(back_populates="preces")  # noqa: F821

    # ---------------------------------------------------------------- M2
    @staticmethod
    def aprekinatCenuArPvn(cena_bez_pvn: Decimal, pvn_likme: Decimal) -> Decimal:
        return noapalot(Decimal(cena_bez_pvn) * (1 + Decimal(pvn_likme) / 100))

    def cenaArPvn(self) -> Decimal:
        """Cena ar PVN = round(cena_bez_pvn × (1 + pvn_likme/100), 2).

        Vienīgā vieta, kur tiek aprēķināta cena ar PVN; to izmanto M2, M3, M4, M8.
        """
        return self.aprekinatCenuArPvn(self.cena_bez_pvn, self.pvn_likme)

    @property
    def pieejamais_daudzums(self) -> int:
        return max(0, self.atlikums - self.rezervets)

    def dati(self, detalizeti: bool = False) -> dict:
        d = {
            "kods": self.kods,
            "nosaukums": self.nosaukums,
            "kategorijas_id": self.kategorijas_id,
            "cena_ar_pvn": str(self.cenaArPvn()),
            "valuta": "EUR",
            "ir_noliktava": self.pieejamais_daudzums > 0,
            "attels": f"/api/preces/{self.kods}/attels" if self.attels else None,
        }
        if detalizeti:
            d.update(
                {
                    "apraksts": self.apraksts,
                    "cena_bez_pvn": str(self.cena_bez_pvn),
                    "pvn_likme": str(self.pvn_likme),
                    "pieejamais_daudzums": self.pieejamais_daudzums,
                }
            )
        return d

    # ------------------------------------------- iekšējā saskarne (PPA 36. tab.)
    @staticmethod
    def rezervet(s: Session, preces_id: int, n: int) -> bool:
        """Atomiski palielina rezervēto daudzumu, ja pietiek pieejamā atlikuma."""
        rez = s.execute(
            update(Prece)
            .where(Prece.id == preces_id, Prece.atlikums - Prece.rezervets >= n)
            .values(rezervets=Prece.rezervets + n)
        )
        return rez.rowcount == 1

    @staticmethod
    def atbrivot(s: Session, preces_id: int, n: int) -> bool:
        """Atomiski samazina rezervēto daudzumu (pasūtījuma atcelšana)."""
        rez = s.execute(
            update(Prece)
            .where(Prece.id == preces_id, Prece.rezervets >= n)
            .values(rezervets=Prece.rezervets - n)
        )
        return rez.rowcount == 1
