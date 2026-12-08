"""K4 "Plānotājs" (PPA 2.1.13., 2.3.5.).

Bezgalīgs cikls ar sleep(300); katra iterācija try/except blokā ar kļūdas
ierakstu žurnālā. Palaiž konteinera ieejas skripts fonā.

Katrā iterācijā:
  1) neapmaksātu pasūtījumu atcelšana pēc apmaksas termiņa (P5.2 7. solis);
  2) apmaksāto pasūtījumu nodošana piegādei (P6.1, vienkāršotā versija);
  3) novecojušu limitu, paroles atjaunošanas žetonu un anonīmo grozu tīrīšana.

Intervāls - vides mainīgais PLANOTAJA_INTERVALS (noklusēti 300 s).
"""
import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import selectinload

from app.db import Sesija
from app.Kontrolieri.PasutijumsKontrolieris import atceltPasutijumu, sutitPazinojumu, veiktAtmaksu
from app.Kontrolieri.PiegadeKontrolieris import nodotPiegadei
from app.Modeli import GrozaIeraksts, ParolesAtjaunosana, Pasutijums, PieprasijumuLimits
from app.Modeli.Pasutijums import GAIDA_APMAKSU
from app.Servisi.Zurnals import Zurnals
from config.config import Config

INTERVALS = Config.PLANOTAJA_INTERVALS
LIMITU_GLABASANA = timedelta(days=1)       # garākais limita logs ir 1 h
ANONIMA_GROZA_GLABASANA = timedelta(days=7)

log = logging.getLogger("lietotne.planotajs")


def _tagad() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def notirit_novecojusos() -> dict[str, int]:
    tagad = _tagad()
    with Sesija.begin() as s:
        limiti = s.execute(
            delete(PieprasijumuLimits).where(PieprasijumuLimits.loga_sakums < tagad - LIMITU_GLABASANA)
        ).rowcount
        zetoni = s.execute(
            delete(ParolesAtjaunosana).where(
                or_(ParolesAtjaunosana.derigs_lidz < tagad, ParolesAtjaunosana.izmantots.is_(True))
            )
        ).rowcount
        grozi = s.execute(
            delete(GrozaIeraksts).where(
                GrozaIeraksts.lietotaja_id.is_(None),
                GrozaIeraksts.pievienots < tagad - ANONIMA_GROZA_GLABASANA,
            )
        ).rowcount
    return {"limiti": limiti, "zetoni": zetoni, "grozi": grozi}


def atcelt_neapmaksatos() -> int:
    """P5.2 7. solis: katram nokavētajam pasūtījumam - P4.2 atcelšanas transakcija."""
    with Sesija() as s:
        ids = s.scalars(
            select(Pasutijums.id).where(Pasutijums.statuss == GAIDA_APMAKSU,
                                        Pasutijums.apmaksas_termins < _tagad())
        ).all()
    skaits = 0
    for pid in ids:
        with Sesija.begin() as s:
            p = s.scalar(select(Pasutijums).options(selectinload(Pasutijums.rindas))
                         .where(Pasutijums.id == pid).with_for_update())
            if p is None or p.statuss != GAIDA_APMAKSU:
                continue  # starplaikā apmaksāts
            atmaksas_id = atceltPasutijumu(s, p, "sistema", "apmaksas termiņš beidzies")
            summa = p.kopsumma
        if atmaksas_id:  # teorētiski nav iespējams statusā "Gaida apmaksu"
            veiktAtmaksu(pid, atmaksas_id, summa)
        sutitPazinojumu(pid, "pasutijums_atcelts",
                        {"iemesls": "pasūtījums netika apmaksāts noteiktajā termiņā", "atmaksa": ""})
        skaits += 1
    return skaits


def viena_iteracija() -> None:
    atcelti = atcelt_neapmaksatos()
    nosutiti = nodotPiegadei()
    rez = notirit_novecojusos()
    if atcelti or nosutiti or any(rez.values()):
        log.info("Atcelti: %s, nodoti piegādei: %s, notīrīts: %s", atcelti, nosutiti, rez)


def galvenais() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log.info("Plānotājs palaists, intervāls %s s", INTERVALS)
    while True:
        try:
            viena_iteracija()
        except Exception as kluda:
            log.exception("Plānotāja iterācija neizdevās")
            Zurnals.ierakstit("sistema", "planotajs", None, "iteracijas_kluda", type(kluda).__name__)
        time.sleep(INTERVALS)


if __name__ == "__main__":
    galvenais()
