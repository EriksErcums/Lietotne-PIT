"""M1 "Lietotāju konti" (PPA 2.1.1., 2.2.1.).

Realizēts: P1.1 reģistrācija, P1.2 pieslēgšanās, atslēgšanās,
P1.3 datu labošana un paroles maiņa, P1.5 paroles atjaunošana,
logi L05, L06, L07, L11.
Vēlāk: P1.4 konta dzēšana.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from flask import Blueprint, g, jsonify, redirect, render_template, request, url_for
from sqlalchemy import select, update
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
from app.Modeli import GrozaIeraksts, Lietotajs, ParolesAtjaunosana
from app.Modeli.Lietotajs import LOMA_PIRCEJS
from app.Servisi.Auth import Auth
from app.Servisi.EpastaServiss import EpastaServiss
from app.Servisi.Limitators import Limitators
from app.Servisi.Zurnals import Zurnals
from config.config import Config

MAX_MEGINAJUMI = 5
BLOKESANAS_LAIKS = timedelta(minutes=15)
EPASTS_AIZNEMTS = "Lietotājs ar šādu e-pastu jau ir reģistrēts."
ZETONA_DERIGUMS = timedelta(hours=1)
ATJAUNOSANAS_ZINA = "Ja e-pasts ir reģistrēts, uz to nosūtīta saite paroles atjaunošanai."
NEDERIGA_SAITE = "Saite ir nederīga vai novecojusi. Lūdzu, pieprasiet jaunu."


def _zetona_hash(zetons: str) -> str:
    return hashlib.sha256(zetons.encode("utf-8")).hexdigest()


def _derigs_zetons(s, zetons: str) -> ParolesAtjaunosana | None:
    """P1.5 3. solis: neizmantots un nenovecojis žetons (DB glabā tikai jaucējkodu)."""
    if not zetons or len(zetons) > 128:
        return None
    return s.scalar(
        select(ParolesAtjaunosana).where(
            ParolesAtjaunosana.zetona_hash == _zetona_hash(zetons),
            ParolesAtjaunosana.izmantots.is_(False),
            ParolesAtjaunosana.derigs_lidz > _tagad(),
        )
    )


def _tagad() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def drosaAdrese(adrese: str | None, noklusejums: str = "/") -> str:
    """Atgriešanās adrese pēc pieslēgšanās: tikai relatīvs ceļš šajā vietnē
    (aizsardzība pret atvērto pāradresāciju uz citu domēnu)."""
    if adrese and adrese.startswith("/") and not adrese.startswith("//") and "\\" not in adrese:
        return adrese
    return noklusejums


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

    # ------------------------------------------------------------ P1.3 datu labošana
    @staticmethod
    @Auth.pieprasitLomu()
    def labot():
        dati = ievaddati()
        kludas: dict[str, str] = {}
        tiri = parbauditPircejaDatus(dati, kludas)
        epasts, kluda = parbauditEpastu(teksts(dati, "epasts"))
        if kluda:
            kludas["epasts"] = kluda
        if kludas:
            return kludas_atbilde(kludas)

        try:
            with Sesija.begin() as s:
                # unikalitātes pārbaude izslēdz paša lietotāja ierakstu
                cits = s.scalar(
                    select(Lietotajs.id).where(Lietotajs.epasts == epasts, Lietotajs.id != g.lietotajs.id)
                )
                if cits is not None:
                    return kludas_atbilde({"epasts": EPASTS_AIZNEMTS}, 409)
                lietotajs = s.get(Lietotajs, g.lietotajs.id, with_for_update=True)
                mainitie = []
                for lauks, vertiba in {**tiri, "epasts": epasts}.items():
                    if getattr(lietotajs, lauks) != vertiba:
                        mainitie.append(lauks)
                        setattr(lietotajs, lauks, vertiba)
                if mainitie:
                    Zurnals.ierakstit(
                        lietotajs.loma, "lietotajs", lietotajs.id, "datu_labosana",
                        "lauki: " + ", ".join(mainitie), s=s,
                    )
        except IntegrityError:
            return kludas_atbilde({"epasts": EPASTS_AIZNEMTS}, 409)

        return jsonify(
            zina="Dati saglabāti." if mainitie else "Izmaiņu nav.",
            lietotajs=lietotajs.publiskie_dati(),
        )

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


    # ------------------------------------------------------------ P1.5 paroles atjaunošana
    @staticmethod
    def pieprasitAtjaunosanu():
        """1.-2. solis: limiti pēc IP un e-pasta, žetons, saite e-pastā.
        Atbilde vienmēr vienāda - konta esamība netiek atklāta."""
        dati = ievaddati()
        epasts_ievade = teksts(dati, "epasts")

        atlauts, sekundes = Limitators.parbaudit("atjaunosana_ip", g.klienta_ip)
        if not atlauts:
            return Limitators.atbilde429(sekundes)
        if not epasts_ievade:
            return kludas_atbilde({"epasts": OBLIGATS})
        atlauts, sekundes = Limitators.parbaudit(
            "atjaunosana_epasts", Limitators.epastaAtslega(epasts_ievade)
        )
        if not atlauts:
            return Limitators.atbilde429(sekundes)

        epasts, kluda = parbauditEpastu(epasts_ievade)
        if kluda:
            return kludas_atbilde({"epasts": kluda})

        zetons = None
        with Sesija.begin() as s:
            lietotajs = s.scalar(select(Lietotajs).where(Lietotajs.epasts == epasts))
            if lietotajs is not None and lietotajs.statuss == "aktivs":
                # iepriekšējās neizmantotās saites kļūst nederīgas
                s.execute(
                    update(ParolesAtjaunosana)
                    .where(ParolesAtjaunosana.lietotaja_id == lietotajs.id,
                           ParolesAtjaunosana.izmantots.is_(False))
                    .values(izmantots=True)
                )
                zetons = secrets.token_hex(32)
                s.add(ParolesAtjaunosana(
                    lietotaja_id=lietotajs.id,
                    zetona_hash=_zetona_hash(zetons),
                    derigs_lidz=_tagad() + ZETONA_DERIGUMS,
                ))
                Zurnals.ierakstit("sistema", "lietotajs", lietotajs.id, "paroles_atjaunosana_pieprasita", s=s)

        if zetons:
            EpastaServiss.sutit(epasts, "paroles_atjaunosana", {
                "vards": lietotajs.vards,
                "saite": f"{Config.VEIKALA_PUBLISKA_ADRESE}/parole/jauna?zetons={zetons}",
            })
        return jsonify(zina=ATJAUNOSANAS_ZINA)

    @staticmethod
    def iestatitJaunuParoli():
        """3.-4. solis: žetona pārbaude, jaunā parole, skaitītāja un bloķēšanas nullēšana."""
        dati = ievaddati()
        parole = dati.get("parole") or ""
        kluda = parbauditParoli(parole, dati.get("parole2") or "")
        if kluda:
            return kludas_atbilde({"parole": kluda})

        with Sesija.begin() as s:
            ieraksts = _derigs_zetons(s, str(dati.get("zetons") or ""))
            if ieraksts is None:
                return jsonify(kluda=NEDERIGA_SAITE), 400
            lietotajs = s.get(Lietotajs, ieraksts.lietotaja_id, with_for_update=True)
            lietotajs.paroles_hash = Auth.jaucejkods(parole)
            lietotajs.neveiksmigi_meginajumi = 0
            lietotajs.blokets_lidz = None
            ieraksts.izmantots = True
            Zurnals.ierakstit("sistema", "lietotajs", lietotajs.id, "parole_atjaunota",
                              lietotaja_id=lietotajs.id, s=s)

        Auth.atslegt()
        return jsonify(zina="Parole nomainīta. Tagad varat pieslēgties ar jauno paroli.")

    # ================================================================ HTML logi
    @staticmethod
    def lapaPieslegties():
        """L05 Pieslēgšanās."""
        atpakal = drosaAdrese(request.args.get("atpakal"))
        if g.get("lietotajs") is not None:
            return redirect(atpakal)
        return render_template("pieslegties.html", atpakal=atpakal)

    @staticmethod
    def lapaRegistreties():
        """L06 Reģistrācija."""
        if g.get("lietotajs") is not None:
            return redirect(url_for("lietotaji_lapas.lapaKonts"))
        return render_template("registreties.html")

    @staticmethod
    def lapaAizmirstaParole():
        """L07 1. daļa: e-pasta ievade."""
        return render_template("aizmirsta_parole.html")

    @staticmethod
    def lapaJaunaParole():
        """L07 2. daļa: jaunās paroles ievade pēc saites atvēršanas."""
        zetons = request.args.get("zetons", "")
        with Sesija() as s:
            derigs = _derigs_zetons(s, zetons) is not None
        return render_template("jauna_parole.html", zetons=zetons, derigs=derigs), (200 if derigs else 400)

    @staticmethod
    def lapaKonts():
        """L11 Mans konts: mani dati, paroles maiņa, pasūtījumu vēsture ar statusa filtru (P6.3)."""
        if g.get("lietotajs") is None:
            return redirect(url_for("lietotaji_lapas.lapaPieslegties", atpakal=request.path))
        from app.Kontrolieri.PasutijumsKontrolieris import pircejaPasutijumi
        from app.Modeli.Pasutijums import STATUSI, STATUSU_TEKSTI

        filtrs = request.args.get("statuss") or None
        return render_template(
            "konts.html",
            lietotajs=g.lietotajs.publiskie_dati(),
            pasutijumi=pircejaPasutijumi(g.lietotajs.id, filtrs),
            statusa_filtrs=filtrs if filtrs in STATUSI else None,
            statusi={st: STATUSU_TEKSTI[st] for st in STATUSI if st != "Jauns"},
        )


bp = Blueprint("lietotaji", __name__, url_prefix="/api/lietotaji")
bp.add_url_rule("/registret", view_func=LietotajsKontrolieris.registret, methods=["POST"])
bp.add_url_rule("/pieslegties", view_func=LietotajsKontrolieris.pieslegties, methods=["POST"])
bp.add_url_rule("/atslegties", view_func=LietotajsKontrolieris.atslegties, methods=["POST"])
bp.add_url_rule("/es", view_func=LietotajsKontrolieris.es, methods=["GET"])
bp.add_url_rule("/es", view_func=LietotajsKontrolieris.labot, methods=["PATCH"])
bp.add_url_rule("/parole", view_func=LietotajsKontrolieris.mainitParoli, methods=["POST"])
bp.add_url_rule("/parole/atjaunot", view_func=LietotajsKontrolieris.pieprasitAtjaunosanu, methods=["POST"])
bp.add_url_rule("/parole/jauna", view_func=LietotajsKontrolieris.iestatitJaunuParoli, methods=["POST"])

lapas = Blueprint("lietotaji_lapas", __name__)
lapas.add_url_rule("/pieslegties", view_func=LietotajsKontrolieris.lapaPieslegties, methods=["GET"])
lapas.add_url_rule("/registreties", view_func=LietotajsKontrolieris.lapaRegistreties, methods=["GET"])
lapas.add_url_rule("/konts", view_func=LietotajsKontrolieris.lapaKonts, methods=["GET"])
lapas.add_url_rule("/aizmirsta-parole", view_func=LietotajsKontrolieris.lapaAizmirstaParole, methods=["GET"])
lapas.add_url_rule("/parole/jauna", view_func=LietotajsKontrolieris.lapaJaunaParole, methods=["GET"])
