"""Kopīgā deklaratīvā bāze visiem ORM modeļiem.

Shēmu DB izveido /sql/init.sql; modeļi to tikai atspoguļo (PPA 3. nod.).
Tāpēc šeit nekad netiek izsaukts Base.metadata.create_all() produkcijā.
"""
from sqlalchemy import BigInteger, Integer, SmallInteger
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import DeclarativeBase

# Bezzīmes veselo skaitļu tipi MySQL; citiem dialektiem (testi) - parastie tipi.
UINT = Integer().with_variant(mysql.INTEGER(unsigned=True), "mysql", "mariadb")
USMALLINT = SmallInteger().with_variant(mysql.SMALLINT(unsigned=True), "mysql", "mariadb")
UTINYINT = SmallInteger().with_variant(mysql.TINYINT(unsigned=True), "mysql", "mariadb")
UBIGINT = BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql", "mariadb")

TABULAS_IESTATIJUMI = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_0900_ai_ci",
}


class Base(DeclarativeBase):
    pass
