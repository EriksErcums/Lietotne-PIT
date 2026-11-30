"""K4 "Plānotājs" (PPA 2.1.13., 2.3.5.).

Bezgalīgs cikls ar sleep(300); katra iterācija try/except blokā ar kļūdas
ierakstu žurnālā. Palaiž konteinera ieejas skripts fonā.

Šajā iterācijā: novecojušu pieprasījumu limitu, paroles atjaunošanas
žetonu un anonīmo grozu tīrīšana.
Vēlāk (M4-M6): neapmaksātu pasūtījumu atcelšana pēc apmaksas_termins_h,
piegādes pieprasījumu nosūtīšana piegādātājam.
"""
import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, or_

from app.db import Sesija
from app.Modeli import GrozaIeraksts, ParolesAtjaunosana, PieprasijumuLimits
from app.Servisi.Zurnals import Zurnals

INTERVALS = 300  # sekundes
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


def viena_iteracija() -> None:
    rez = notirit_novecojusos()
    if any(rez.values()):
        log.info("Notīrīts: %s", rez)
    # TODO M4/M5: atcelt pasūtījumus, kuru apmaksas_termins ir pagājis (P5.2 7. solis)
    # TODO M6: nodot piegādātājam piegādes ar statusu "pieprasita" (P6.1)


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
