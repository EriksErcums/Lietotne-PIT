"""Tabula "piegadataji" - piegādes pakalpojumu sniedzēji (PPA 25. tabula; P6, P9.2)."""
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from .bazes import TABULAS_IESTATIJUMI, UINT, Base


class Piegadatajs(Base):
    __tablename__ = "piegadataji"
    __table_args__ = TABULAS_IESTATIJUMI

    id: Mapped[int] = mapped_column(UINT, primary_key=True, autoincrement=True)
    nosaukums: Mapped[str] = mapped_column(String(50), nullable=False)
    api_adrese: Mapped[str] = mapped_column(String(255), nullable=False)
