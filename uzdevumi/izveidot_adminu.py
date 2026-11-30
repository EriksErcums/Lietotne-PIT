"""Pirmā administratora konta izveide (PPS P9.3, PPA 2.3.4.).

Palaišana:
    docker compose exec lietotne python -m uzdevumi.izveidot_adminu

Parole tiek ievadīta interaktīvi un netiek parādīta ekrānā.
"""
import getpass
import sys

from sqlalchemy import select

from app.db import Sesija
from app.Kontrolieri.Validacija import parbauditEpastu, parbauditParoli
from app.Modeli import Lietotajs
from app.Modeli.Lietotajs import LOMA_ADMINISTRATORS
from app.Servisi.Auth import Auth
from app.Servisi.Zurnals import Zurnals


def ievadit(uzaicinajums: str, max_garums: int) -> str:
    while True:
        v = input(uzaicinajums).strip()
        if 1 <= len(v) <= max_garums:
            return v
        print(f"  Vērtībai jābūt 1-{max_garums} simbolus garai.")


def galvenais() -> int:
    print("Lietotne - administratora konta izveide\n")
    vards = ievadit("Vārds: ", 30)
    uzvards = ievadit("Uzvārds: ", 30)

    while True:
        epasts, kluda = parbauditEpastu(input("E-pasts: ").strip())
        if not kluda:
            break
        print(f"  {kluda}")

    while True:
        parole = getpass.getpass("Parole: ")
        kluda = parbauditParoli(parole, getpass.getpass("Atkārtota parole: "))
        if not kluda:
            break
        print(f"  {kluda}")

    with Sesija.begin() as s:
        if s.scalar(select(Lietotajs.id).where(Lietotajs.epasts == epasts)):
            print("Kļūda: lietotājs ar šādu e-pastu jau eksistē.", file=sys.stderr)
            return 1
        admins = Lietotajs(
            loma=LOMA_ADMINISTRATORS,
            vards=vards,
            uzvards=uzvards,
            epasts=epasts,
            paroles_hash=Auth.jaucejkods(parole),
            piekrisana=True,
            jamaina_parole=False,
        )
        s.add(admins)
        s.flush()
        Zurnals.ierakstit("sistema", "lietotajs", admins.id, "admina_izveide", "izveidot_adminu.py", s=s)

    print(f"Administrators {epasts} izveidots (id={admins.id}).")
    return 0


if __name__ == "__main__":
    sys.exit(galvenais())
