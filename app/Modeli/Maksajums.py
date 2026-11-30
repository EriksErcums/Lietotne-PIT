"""Tabula "maksajumi" - apmaksas un atmaksas darījumi (PPA 29. tabula; P5, P4.2)."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Enum, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .bazes import TABULAS_IESTATIJUMI, UINT, Base


class Maksajums(Base):
    __tablename__ = "maksajumi"
    __table_args__ = TABULAS_IESTATIJUMI

    id: Mapped[int] = mapped_column(UINT, primary_key=True, autoincrement=True)
    pasutijuma_id: Mapped[int] = mapped_column(
        UINT, ForeignKey("pasutijumi.id", ondelete="RESTRICT"), nullable=False
    )
    # UNIQUE novērš atkārtota paziņojuma dubultu apstrādi (P5.2)
    arejais_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    veids: Mapped[str] = mapped_column(
        Enum("maksajums", "atmaksa", name="maksajuma_veids"), nullable=False
    )
    summa: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    rezultats: Mapped[str] = mapped_column(
        Enum("veiksmigs", "neveiksmigs", "atcelts", name="maksajuma_rezultats"), nullable=False
    )
    sanemts: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )

    pasutijums: Mapped["Pasutijums"] = relationship(back_populates="maksajumi")  # noqa: F821
