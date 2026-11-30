"""Konfigurācijas audita palīgs (PKV 3. nod.): vai /sql/init.sql shēma atbilst ORM modeļiem.

Salīdzina reālo DB (izveidotu ar init.sql) ar app/Modeli:
tabulas, kolonnas, NULL, primārās atslēgas, UNIQUE un ārējās atslēgas ar ON DELETE.

Palaišana konteinerā:
    docker compose exec lietotne python -m testi.shemas_parbaude
"""
import sys

from sqlalchemy import inspect

from app.db import engine
from app.Modeli import Base


def _unikalie(insp, tabula) -> set[tuple[str, ...]]:
    rez = {tuple(u["column_names"]) for u in insp.get_unique_constraints(tabula)}
    rez |= {tuple(i["column_names"]) for i in insp.get_indexes(tabula) if i.get("unique")}
    return rez


def parbaudit() -> list[str]:
    insp = inspect(engine)
    kludas: list[str] = []
    db_tabulas = set(insp.get_table_names())
    modelu_tabulas = set(Base.metadata.tables)

    for t in sorted(db_tabulas ^ modelu_tabulas):
        kludas.append(f"Tabula {t} ir tikai {'DB' if t in db_tabulas else 'modeļos'}")

    for nosaukums in sorted(db_tabulas & modelu_tabulas):
        tabula = Base.metadata.tables[nosaukums]
        db_kol = {k["name"]: k for k in insp.get_columns(nosaukums)}
        for k in sorted(set(db_kol) ^ set(tabula.c.keys())):
            kludas.append(f"{nosaukums}.{k}: kolonna ir tikai {'DB' if k in db_kol else 'modelī'}")
        for kol in tabula.c:
            if kol.name in db_kol and db_kol[kol.name]["nullable"] != kol.nullable:
                kludas.append(f"{nosaukums}.{kol.name}: NULL atšķiras (DB={db_kol[kol.name]['nullable']})")

        db_pk = tuple(insp.get_pk_constraint(nosaukums)["constrained_columns"])
        if db_pk != tuple(c.name for c in tabula.primary_key.columns):
            kludas.append(f"{nosaukums}: primārā atslēga atšķiras (DB={db_pk})")

        db_uniq = _unikalie(insp, nosaukums)
        for kol in tabula.c:
            if kol.unique and (kol.name,) not in db_uniq:
                kludas.append(f"{nosaukums}.{kol.name}: DB trūkst UNIQUE")
        for c in tabula.constraints:
            if c.__class__.__name__ == "UniqueConstraint":
                if tuple(col.name for col in c.columns) not in db_uniq:
                    kludas.append(f"{nosaukums}: DB trūkst UNIQUE {c.name}")

        db_fk = {
            (tuple(f["constrained_columns"]), f["referred_table"]): (f.get("options", {}).get("ondelete") or "RESTRICT").upper()
            for f in insp.get_foreign_keys(nosaukums)
        }
        for fk in tabula.foreign_keys:
            atslega = ((fk.parent.name,), fk.column.table.name)
            if atslega not in db_fk:
                kludas.append(f"{nosaukums}.{fk.parent.name}: DB trūkst ārējās atslēgas")
            elif db_fk[atslega] != (fk.ondelete or "RESTRICT").upper():
                kludas.append(
                    f"{nosaukums}.{fk.parent.name}: ON DELETE atšķiras (DB={db_fk[atslega]}, modelis={fk.ondelete})"
                )
    return kludas


if __name__ == "__main__":
    rezultats = parbaudit()
    for k in rezultats:
        print("  -", k)
    print("Shēma atbilst modeļiem." if not rezultats else f"Atrastas {len(rezultats)} neatbilstības.")
    sys.exit(1 if rezultats else 0)
