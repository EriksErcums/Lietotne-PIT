"""Tabula "paroles_atjaunosana" - vienreizējās saites (PPA 21. tabula; P1.5)."""
from datetime import datetime

from sqlalchemy import Boolean, CHAR, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from .bazes import TABULAS_IESTATIJUMI, UINT, Base


class ParolesAtjaunosana(Base):
    __tablename__ = "paroles_atjaunosana"
    __table_args__ = TABULAS_IESTATIJUMI

    id: Mapped[int] = mapped_column(UINT, primary_key=True, autoincrement=True)
    lietotaja_id: Mapped[int] = mapped_column(
        UINT, ForeignKey("lietotaji.id", ondelete="CASCADE"), nullable=False
    )
    # DB glabā tikai žetona SHA-256 jaucējkodu, nevis pašu žetonu
    zetona_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False, unique=True)
    derigs_lidz: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    izmantots: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
