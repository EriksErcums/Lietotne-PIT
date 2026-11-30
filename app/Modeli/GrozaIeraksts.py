"""Tabula "groza_ieraksti" - pirkumu groza saturs (PPA 24. tabula; P3)."""
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, delete, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from .bazes import TABULAS_IESTATIJUMI, UINT, UTINYINT, Base
from .Prece import Prece, noapalot

MAX_DAUDZUMS = 99


class GrozaIeraksts(Base):
    __tablename__ = "groza_ieraksti"
    __table_args__ = (
        # viena prece vienā grozā ir tikai vienā rindā (NULL vērtības nekonfliktē)
        UniqueConstraint("lietotaja_id", "preces_id", name="uq_grozs_lietotajs_prece"),
        UniqueConstraint("sesijas_id", "preces_id", name="uq_grozs_sesija_prece"),
        TABULAS_IESTATIJUMI,
    )

    id: Mapped[int] = mapped_column(UINT, primary_key=True, autoincrement=True)
    lietotaja_id: Mapped[Optional[int]] = mapped_column(
        UINT, ForeignKey("lietotaji.id", ondelete="CASCADE")
    )
    sesijas_id: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    preces_id: Mapped[int] = mapped_column(
        UINT, ForeignKey("preces.id", ondelete="CASCADE"), nullable=False
    )
    daudzums: Mapped[int] = mapped_column(UTINYINT, nullable=False)
    pievienots: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )

    prece: Mapped["Prece"] = relationship()

    # ------------------------------------------- iekšējā saskarne (PPA 36. tab.)
    @staticmethod
    def filtrs(lietotaja_id: Optional[int], sesijas_id: Optional[str]):
        """Groza identifikācija: pieslēgtam pircējam pēc lietotaja_id, citādi pēc sesijas_id."""
        if lietotaja_id is not None:
            return GrozaIeraksts.lietotaja_id == lietotaja_id
        return GrozaIeraksts.sesijas_id == sesijas_id

    @staticmethod
    def saturs(s: Session, lietotaja_id: Optional[int], sesijas_id: Optional[str]) -> dict:
        """Groza rindas un kopsummas (bez PVN, PVN, ar PVN) - P3.2, L04."""
        if lietotaja_id is None and not sesijas_id:
            ieraksti = []
        else:
            ieraksti = s.scalars(
                select(GrozaIeraksts)
                .join(GrozaIeraksts.prece)
                .where(GrozaIeraksts.filtrs(lietotaja_id, sesijas_id))
                .order_by(GrozaIeraksts.pievienots, GrozaIeraksts.id)
            ).all()

        rindas = []
        bez_pvn = Decimal("0.00")
        ar_pvn = Decimal("0.00")
        skaits = 0
        for ier in ieraksti:
            p = ier.prece
            rinda_bez = noapalot(p.cena_bez_pvn * ier.daudzums)
            rinda_ar = noapalot(p.cenaArPvn() * ier.daudzums)
            bez_pvn += rinda_bez
            ar_pvn += rinda_ar
            skaits += ier.daudzums
            rindas.append(
                {
                    "kods": p.kods,
                    "nosaukums": p.nosaukums,
                    "daudzums": ier.daudzums,
                    "cena_ar_pvn": str(p.cenaArPvn()),
                    "summa_ar_pvn": str(rinda_ar),
                    "pieejamais_daudzums": p.pieejamais_daudzums,
                    "pieejams": p.pieejams == "Jā",
                }
            )
        return {
            "rindas": rindas,
            "precu_skaits": skaits,
            "summa_bez_pvn": str(bez_pvn),
            "pvn_summa": str(ar_pvn - bez_pvn),
            "kopsumma_ar_pvn": str(ar_pvn),
            "valuta": "EUR",
        }

    @staticmethod
    def apvienot(s: Session, sesijas_id: Optional[str], lietotaja_id: int) -> None:
        """Pēc pieslēgšanās pārceļ sesijas grozu uz pircēja grozu (P1.2 4. solis)."""
        if not sesijas_id:
            return
        sesijas_rindas = s.scalars(
            select(GrozaIeraksts).where(GrozaIeraksts.sesijas_id == sesijas_id)
        ).all()
        if not sesijas_rindas:
            return
        esosie = {
            g.preces_id: g
            for g in s.scalars(
                select(GrozaIeraksts).where(GrozaIeraksts.lietotaja_id == lietotaja_id)
            ).all()
        }
        for rinda in sesijas_rindas:
            if rinda.preces_id in esosie:
                merkis = esosie[rinda.preces_id]
                merkis.daudzums = min(MAX_DAUDZUMS, merkis.daudzums + rinda.daudzums)
                s.delete(rinda)
            else:
                rinda.lietotaja_id = lietotaja_id
                rinda.sesijas_id = None
        s.flush()

    @staticmethod
    def iztuksot(s: Session, lietotaja_id: int) -> None:
        s.execute(delete(GrozaIeraksts).where(GrozaIeraksts.lietotaja_id == lietotaja_id))
