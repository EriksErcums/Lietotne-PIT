"""Tabula "pasutijumi" - pasūtījumi (PPA 27. tabula; P4, P5, P6, P8)."""
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .bazes import TABULAS_IESTATIJUMI, UINT, Base

JAUNS = "Jauns"
GAIDA_APMAKSU = "Gaida apmaksu"
APMAKSATS = "Apmaksāts"
NOSUTITS = "Nosūtīts"
PIEGADATS = "Piegādāts"
ATCELTS = "Atcelts"

STATUSI = (JAUNS, GAIDA_APMAKSU, APMAKSATS, NOSUTITS, PIEGADATS, ATCELTS)
# Aktīvi pasūtījumi neļauj dzēst kontu (P1.4) un preci (P7.3)
AKTIVI_STATUSI = (JAUNS, GAIDA_APMAKSU, APMAKSATS, NOSUTITS)
# Pircējs drīkst atcelt, kamēr pasūtījums nav nodots piegādei (P4.2)
ATCELAMI_STATUSI = (GAIDA_APMAKSU, APMAKSATS)
# Statusi, kas tiek ieskaitīti pārdošanā (P8.2)
APMAKSATI_STATUSI = (APMAKSATS, NOSUTITS, PIEGADATS)

# Pircējam saprotami statusu nosaukumi lietotāja saskarnē
STATUSU_TEKSTI = {
    JAUNS: "Jauns",
    GAIDA_APMAKSU: "Gaida apmaksu",
    APMAKSATS: "Apmaksāts - tiek sagatavots",
    NOSUTITS: "Pasūtījums ir ceļā",
    PIEGADATS: "Saņemts",
    ATCELTS: "Atcelts",
}


class Pasutijums(Base):
    __tablename__ = "pasutijumi"
    __table_args__ = TABULAS_IESTATIJUMI

    # Atļautās statusu pārejas (PPA 7. att. stāvokļu diagramma; P8.1)
    ATLAUTAS_PAREJAS: dict[str, tuple[str, ...]] = {
        JAUNS: (GAIDA_APMAKSU, ATCELTS),
        GAIDA_APMAKSU: (APMAKSATS, ATCELTS),
        APMAKSATS: (NOSUTITS, ATCELTS),
        NOSUTITS: (PIEGADATS,),
        PIEGADATS: (),
        ATCELTS: (),
    }

    id: Mapped[int] = mapped_column(UINT, primary_key=True, autoincrement=True)
    numurs: Mapped[str] = mapped_column(String(12), nullable=False, unique=True)
    lietotaja_id: Mapped[Optional[int]] = mapped_column(
        UINT, ForeignKey("lietotaji.id", ondelete="RESTRICT")
    )
    izveidots: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, index=True, server_default=func.current_timestamp()
    )
    statuss: Mapped[str] = mapped_column(
        Enum(*STATUSI, name="pasutijuma_statuss"), nullable=False, index=True, default=JAUNS
    )
    piegades_veida_id: Mapped[int] = mapped_column(
        UINT, ForeignKey("piegades_veidi.id", ondelete="RESTRICT"), nullable=False
    )
    piegades_izmaksas: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    sanemejs: Mapped[str] = mapped_column(String(61), nullable=False)
    talrunis: Mapped[str] = mapped_column(String(12), nullable=False)
    adrese: Mapped[str] = mapped_column(String(170), nullable=False)
    apmaksas_veids: Mapped[str] = mapped_column(
        Enum("karte", "internetbanka", name="apmaksas_veids"), nullable=False
    )
    summa_bez_pvn: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    pvn_summa: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    kopsumma: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    apmaksas_termins: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    manuala_apstrade: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    rindas: Mapped[list["PasutijumaRinda"]] = relationship(  # noqa: F821
        back_populates="pasutijums", cascade="all, delete-orphan"
    )
    piegades_veids: Mapped["PiegadesVeids"] = relationship()  # noqa: F821
    lietotajs: Mapped[Optional["Lietotajs"]] = relationship()  # noqa: F821
    piegade: Mapped[Optional["Piegade"]] = relationship(  # noqa: F821
        back_populates="pasutijums", uselist=False
    )
    maksajumi: Mapped[list["Maksajums"]] = relationship(back_populates="pasutijums")  # noqa: F821

    def varMainitUz(self, jaunais: str) -> bool:
        return jaunais in self.ATLAUTAS_PAREJAS.get(self.statuss, ())

    def mainitStatusu(self, jaunais: str) -> bool:
        """Maina statusu tikai pa atļautu pāreju; nepieļaujamu pāreju noraida.

        Žurnāla ierakstu un e-pastu veido izsaucējs (M5, M6, M8, K4),
        jo tikai tas zina avotu un administratora identifikatoru.
        """
        if not self.varMainitUz(jaunais):
            return False
        self.statuss = jaunais
        return True
