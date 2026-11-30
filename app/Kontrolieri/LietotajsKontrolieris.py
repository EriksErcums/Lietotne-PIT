"""M1 "Lietotāju konti" (PPA 2.1.1., 2.2.1.).

Šajā iterācijā realizēts: P1.1 reģistrācija, P1.2 pieslēgšanās,
atslēgšanās, pašreizējā lietotāja dati un paroles maiņa (P1.3 daļa).
Vēlāk: P1.3 datu labošana, P1.4 konta dzēšana, P1.5 paroles atjaunošana.
"""
from datetime import datetime, timedelta, timezone

from flask import Blueprint, g, jsonify
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import Sesija
from app.Kontrolieri.Validacija import (
    OBLIGATS,
    ievaddati,
    kludas_atbilde,
    parbauditEpastu,
    parbauditParoli,
    parbauditPircejaDatus,
    teksts,
)
from app.Modeli import GrozaIeraksts, Lietotajs
from app.Modeli.Lietotajs import LOMA_PIRCEJS
from app.Servisi.Auth import Auth
from app.Servisi.EpastaServiss import EpastaServiss
from app.Servisi.Limitators import Limitators
from app.Servisi.Zurnals import Zurnals

MAX_MEGINAJUMI = 5
BLOKESANAS_LAIKS = timedelta(minutes=15)
EPASTS_AIZNEMTS = "Lietotājs ar šādu e-pastu jau ir reģistrēts."


def _tagad() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class LietotajsKontrolieris:
    # ------------------------------------------------------------ P1.1
    @staticmethod
    def registret():
        atlauts, sekundes = Limitators.parbaudit("registracija", g.klienta_ip)
        if not atlauts:
            return Limitators.atbilde429(sekundes)

        dati = ievaddati()
        kludas: dict[str, str] = {}
        tiri = parbauditPircejaDatus(dati, kludas)

        epasts, kluda = parbauditEpastu(teksts(dati, "epasts"))
        if kluda:
            kludas["epasts"] = kluda

        parole = dati.get("parole") or ""
        kluda = parbauditParoli(parole, dati.get("parole2") or "")
        if kluda:
            kludas["parole"] = kluda

        if dati.get("piekrisana") not in (True, "1", "on", "true", 1):
            kludas["piekrisana"] = "Lai reģistrētos, jāpiekrīt datu apstrādei."

        if kludas:
            return kludas_atbilde(kludas)

        try:
            with Sesija.begin() as s:
                if s.scalar(select(Lietotajs.id).where(Lietotajs.epasts == epasts)) is not None:
                    return kludas_atbilde({"epasts": EPASTS_AIZNEMTS}, 409)
                lietotajs = Lietotajs(
                    loma=LOMA_PIRCEJS,
                    epasts=epasts,
                    paroles_hash=Auth.jaucejkods(parole),
                    piekrisana=True,
                    **tiri,
                )
                s.add(lietotajs)
                s.flush()
                Zurnals.ierakstit(
                    "pircejs", "lietotajs", lietotajs.id, "registracija",
                    lietotaja_id=lietotajs.id, s=s,
                )
        except IntegrityError:  # paralēla reģistrācija ar to pašu e-pastu
            return kludas_atbilde({"epasts": EPASTS_AIZNEMTS}, 409)

        EpastaServiss.sutit(epasts, "registracija", {"vards": tiri["vards"], "epasts": epasts})
        return jsonify(zina="Reģistrācija veiksmīga. Lūdzu, pieslēdzieties."), 201

    # ------------------------------------------------------------ P1.2
    @staticmethod
    def pieslegties():
        atlauts, sekundes = Limitators.parbaudit("pieslegsanas", g.klienta_ip)
        if not atlauts:
            return Limitators.atbilde429(sekundes)

        dati = ievaddati()
        epasts = teksts(dati, "epasts").lower()
        parole = dati.get("parole") or ""
        if not epasts or not parole:
            return kludas_atbilde(
                {k: OBLIGATS for k, v in (("epasts", epasts), ("parole", parole)) if not v}
            )

        nepareizi = jsonify(kluda="Nepareizs e-pasts vai parole.")
        vecais_sesijas_id = Auth.sesijasId()

        with Sesija.begin() as s:
            lietotajs = s.scalar(
                select(Lietotajs).where(Lietotajs.epasts == epasts).with_for_update()
            )
            tagad = _tagad()

            if lietotajs is not None and lietotajs.blokets_lidz and lietotajs.blokets_lidz > tagad:
                minutes = int((lietotajs.blokets_lidz - tagad).total_seconds() // 60) + 1
                return jsonify(
                    kluda=f"Konts īslaicīgi bloķēts pēc vairākiem neveiksmīgiem mēģinājumiem. "
                          f"Mēģiniet vēlreiz pēc {minutes} min."
                ), 423

            if not Auth.parbauditParoli(parole, lietotajs.paroles_hash if lietotajs else None):
                if lietotajs is not None:
                    lietotajs.neveiksmigi_meginajumi += 1
                    if lietotajs.neveiksmigi_meginajumi >= MAX_MEGINAJUMI:
                        lietotajs.blokets_lidz = tagad + BLOKESANAS_LAIKS
                        lietotajs.neveiksmigi_meginajumi = 0
                    Zurnals.ierakstit(
                        "sistema", "lietotajs", lietotajs.id, "pieslegsanas_neveiksmiga",
                        f"meginajums; blokets_lidz={lietotajs.blokets_lidz}", s=s,
                    )
                else:
                    Zurnals.ierakstit(
                        "sistema", "lietotajs", None, "pieslegsanas_neveiksmiga",
                        "nezinams e-pasts", s=s,
                    )
                return nepareizi, 401

            if lietotajs.statuss != "aktivs":
                Zurnals.ierakstit(
                    "sistema", "lietotajs", lietotajs.id, "pieslegsanas_bloketam", s=s
                )
                return jsonify(kluda="Konts ir bloķēts. Sazinieties ar veikala administrāciju."), 403

            lietotajs.neveiksmigi_meginajumi = 0
            lietotajs.blokets_lidz = None
            GrozaIeraksts.apvienot(s, vecais_sesijas_id, lietotajs.id)
            Zurnals.ierakstit(
                lietotajs.loma, "lietotajs", lietotajs.id, "pieslegsanas",
                lietotaja_id=lietotajs.id, s=s,
            )

        Auth.pieslegt(lietotajs)
        return jsonify(
            zina="Pieslēgšanās veiksmīga.",
            lietotajs=lietotajs.publiskie_dati(),
            jamaina_parole=bool(lietotajs.jamaina_parole),
        )

    # ------------------------------------------------------------ atslēgšanās
    @staticmethod
    def atslegties():
        Auth.atslegt()
        return jsonify(zina="Jūs esat atslēdzies.")

    # ------------------------------------------------------------ L11
    @staticmethod
    @Auth.pieprasitLomu()
    def es():
        return jsonify(lietotajs=g.lietotajs.publiskie_dati())

    # ------------------------------------------------------------ P1.3 (paroles maiņa)
    @staticmethod
    @Auth.pieprasitLomu()
    def mainitParoli():
        dati = ievaddati()
        jauna = dati.get("jauna_parole") or ""
        kluda = parbauditParoli(jauna, dati.get("jauna_parole2") or "")
        if kluda:
            return kludas_atbilde({"jauna_parole": kluda})

        with Sesija.begin() as s:
            lietotajs = s.get(Lietotajs, g.lietotajs.id, with_for_update=True)
            if not Auth.parbauditParoli(dati.get("pasreizeja_parole") or "", lietotajs.paroles_hash):
                return kludas_atbilde({"pasreizeja_parole": "Pašreizējā parole nav pareiza."})
            lietotajs.paroles_hash = Auth.jaucejkods(jauna)
            lietotajs.jamaina_parole = False
            Zurnals.ierakstit(lietotajs.loma, "lietotajs", lietotajs.id, "paroles_maina", s=s)

        Auth.pieslegt(lietotajs)  # jauns sesijas identifikators pēc paroles maiņas
        return jsonify(zina="Parole nomainīta.")


bp = Blueprint("lietotaji", __name__, url_prefix="/api/lietotaji")
bp.add_url_rule("/registret", view_func=LietotajsKontrolieris.registret, methods=["POST"])
bp.add_url_rule("/pieslegties", view_func=LietotajsKontrolieris.pieslegties, methods=["POST"])
bp.add_url_rule("/atslegties", view_func=LietotajsKontrolieris.atslegties, methods=["POST"])
bp.add_url_rule("/es", view_func=LietotajsKontrolieris.es, methods=["GET"])
bp.add_url_rule("/parole", view_func=LietotajsKontrolieris.mainitParoli, methods=["POST"])
