"""M4 "Pasūtījumi" (PPA 2.1.4., 2.2.4.): P4.1 pasūtījuma izveide, P4.2 atcelšana,
logi L08 (noformēšana) un L12 (pasūtījuma detaļas), vēsture L11 (P6.3).

Kopīgās funkcijas atceltPasutijumu(), veiktAtmaksu() un sutitPazinojumu()
izmanto arī M5 (apmaksa), M6 (piegāde) un K4 (plānotājs).
"""
import re
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from flask import Blueprint, abort, g, jsonify, redirect, render_template, request, url_for
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.Adapteri.ApmaksasAdapteris import ApmaksaNavPieejama, ApmaksasAdapteris
from app.db import Sesija
from app.Kontrolieri.Validacija import OBLIGATS, ievaddati, kludas_atbilde, teksts
from app.Modeli import (
    GrozaIeraksts, Konfiguracija, Maksajums, Pasutijums, PasutijumaRinda,
    Piegade, PiegadesVeids, Prece,
)
from app.Modeli.Lietotajs import LOMA_PIRCEJS
from app.Modeli.Pasutijums import (
    APMAKSATS, ATCELAMI_STATUSI, ATCELTS, GAIDA_APMAKSU, STATUSI, STATUSU_TEKSTI,
)
from app.Modeli.Prece import noapalot
from app.Servisi.Auth import Auth
from app.Servisi.EpastaServiss import EpastaServiss
from app.Servisi.Zurnals import Zurnals
from config.config import Config

TALRUNIS_RE = re.compile(r"^\+371\d{8}$")
INDEKSS_RE = re.compile(r"^LV-\d{4}$")
APMAKSAS_VEIDI = {"karte": "Maksājumu karte", "internetbanka": "Internetbanka"}
APMAKSA_NAV_PIEEJAMA = "Apmaksas pakalpojums pašlaik nav pieejams. Pasūtījums ir saglabāts - mēģiniet apmaksāt vēlāk."


def _tagad() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _eur(summa: Decimal) -> str:
    vesela, _, dalas = f"{Decimal(summa):,.2f}".partition(".")
    return f"{vesela.replace(',', ' ')},{dalas} EUR"


# =================================================================== kopīgās funkcijas
def pasutijumaSaite(numurs: str) -> str:
    return f"{Config.VEIKALA_PUBLISKA_ADRESE}/pasutijums/{numurs}"


def sutitPazinojumu(pasutijuma_id: int, sablons: str, papildu: dict | None = None) -> None:
    """Nosūta pircējam e-pastu par pasūtījumu (K2). Kļūda nepārtrauc darbību."""
    with Sesija() as s:
        p = s.scalar(
            select(Pasutijums)
            .options(selectinload(Pasutijums.rindas).selectinload(PasutijumaRinda.prece),
                     selectinload(Pasutijums.lietotajs), selectinload(Pasutijums.piegades_veids))
            .where(Pasutijums.id == pasutijuma_id)
        )
        if p is None or p.lietotajs is None:
            return  # konts dzēsts (P1.4) - adresāta nav
        dati = {
            "vards": p.lietotajs.vards,
            "numurs": p.numurs,
            "kopsumma": _eur(p.kopsumma),
            "piegades_veids": p.piegades_veids.nosaukums,
            "piegades_izmaksas": _eur(p.piegades_izmaksas),
            "adrese": p.adrese,
            "termins": p.apmaksas_termins.strftime("%d.%m.%Y %H:%M") + " (UTC)",
            "saite": pasutijumaSaite(p.numurs),
            "rindas": "\n".join(
                f"  {r.prece.nosaukums} × {r.daudzums} = {_eur(noapalot(r.cenaArPvn() * r.daudzums))}"
                for r in p.rindas
            ),
            **(papildu or {}),
        }
        epasts = p.lietotajs.epasts
    EpastaServiss.sutit(epasts, sablons, dati)


def atceltPasutijumu(s: Session, p: Pasutijums, avots: str, iemesls: str) -> str | None:
    """P4.2 3. solis vienā transakcijā: statuss "Atcelts", rezervētā atlikuma atbrīvošana,
    nenosūtītas piegādes dzēšana. Pasūtījumam jābūt bloķētam (FOR UPDATE).
    Atgriež veiksmīgā maksājuma ārējo id, ja vajag atmaksu (izsaucējs to veic pēc COMMIT)."""
    bija_apmaksats = p.statuss == APMAKSATS
    if not p.mainitStatusu(ATCELTS):
        raise ValueError(f"Pasūtījumu statusā \"{p.statuss}\" nevar atcelt")
    for r in p.rindas:
        Prece.atbrivot(s, r.preces_id, r.daudzums)
    s.execute(delete(Piegade).where(Piegade.pasutijuma_id == p.id, Piegade.statuss == "pieprasita"))
    Zurnals.ierakstit(avots, "pasutijums", p.id, "statuss_atcelts", iemesls, s=s)

    if not bija_apmaksats:
        return None
    return s.scalar(
        select(Maksajums.arejais_id).where(
            Maksajums.pasutijuma_id == p.id, Maksajums.veids == "maksajums",
            Maksajums.rezultats == "veiksmigs",
        )
    )


def veiktAtmaksu(pasutijuma_id: int, arejais_id: str, summa: Decimal) -> bool:
    """P4.2 4. solis: atmaksa ārējā sistēmā un ieraksts tabulā maksajumi.
    Ja atmaksa neizdodas - pasūtījums tiek atzīmēts manuālai apstrādei."""
    try:
        atmaksas_id = ApmaksasAdapteris.atmaksat(arejais_id, summa)
    except ApmaksaNavPieejama as kluda:
        with Sesija.begin() as s:
            p = s.get(Pasutijums, pasutijuma_id)
            p.manuala_apstrade = True
            Zurnals.ierakstit("apmaksa", "pasutijums", pasutijuma_id, "atmaksa_neizdevas", str(kluda)[:200], s=s)
        return False
    with Sesija.begin() as s:
        s.add(Maksajums(pasutijuma_id=pasutijuma_id, arejais_id=atmaksas_id, veids="atmaksa",
                        summa=summa, rezultats="veiksmigs"))
        Zurnals.ierakstit("apmaksa", "pasutijums", pasutijuma_id, "atmaksa", f"{summa} EUR", s=s)
    return True


def uzsaktApmaksu(numurs: str, kopsumma: Decimal, veids: str, pasutijuma_id: int) -> str | None:
    """P5.1: atgriež apmaksas lapas URL vai None, ja ārējā sistēma nav pieejama."""
    try:
        return ApmaksasAdapteris.uzsakt(numurs, kopsumma, veids)
    except ApmaksaNavPieejama as kluda:
        Zurnals.ierakstit("apmaksa", "pasutijums", pasutijuma_id, "apmaksa_nav_pieejama", str(kluda)[:200])
        return None


def pircejaPasutijumi(lietotaja_id: int, statuss: str | None = None) -> list[dict]:
    """P6.3: tikai pieslēgtā pircēja pasūtījumi, jaunākie vispirms."""
    stmt = (select(Pasutijums).where(Pasutijums.lietotaja_id == lietotaja_id)
            .order_by(Pasutijums.izveidots.desc(), Pasutijums.id.desc()))
    if statuss in STATUSI:
        stmt = stmt.where(Pasutijums.statuss == statuss)
    with Sesija() as s:
        return [
            {"numurs": p.numurs, "izveidots": p.izveidots, "statuss": p.statuss,
             "statuss_teksts": STATUSU_TEKSTI[p.statuss], "kopsumma": p.kopsumma}
            for p in s.scalars(stmt)
        ]


def _ieladet_savu(s: Session, numurs: str, bloket: bool = False) -> Pasutijums | None:
    """Pasūtījums tikai tad, ja tas pieder pieslēgtajam pircējam (lietotāja id no sesijas)."""
    stmt = select(Pasutijums).where(Pasutijums.numurs == numurs, Pasutijums.lietotaja_id == g.lietotajs.id)
    if bloket:
        stmt = stmt.with_for_update()
    return s.scalar(stmt)


def _parbaudit_piegades_datus(dati: dict) -> tuple[dict, dict]:
    kludas, tiri = {}, {}
    for lauks, garums in (("sanemejs", 61), ("adrese_iela", 100), ("adrese_pilseta", 50)):
        v = teksts(dati, lauks)
        if not v:
            kludas[lauks] = OBLIGATS
        elif len(v) > garums:
            kludas[lauks] = f"Vērtība nedrīkst pārsniegt {garums} simbolus."
        tiri[lauks] = v
    talrunis = teksts(dati, "talrunis").replace(" ", "")
    if not TALRUNIS_RE.match(talrunis):
        kludas["talrunis"] = OBLIGATS if not talrunis else "Tālrunim jābūt formātā +371xxxxxxxx."
    tiri["talrunis"] = talrunis
    indekss = teksts(dati, "adrese_indekss").upper()
    if not INDEKSS_RE.match(indekss):
        kludas["adrese_indekss"] = OBLIGATS if not indekss else "Pasta indeksam jābūt formātā LV-1234."
    tiri["adrese_indekss"] = indekss
    try:
        tiri["piegades_veida_id"] = int(dati.get("piegades_veida_id"))
    except (TypeError, ValueError):
        kludas["piegades_veida_id"] = "Izvēlieties piegādes veidu."
    veids = dati.get("apmaksas_veids")
    if veids not in APMAKSAS_VEIDI:
        kludas["apmaksas_veids"] = "Izvēlieties apmaksas veidu."
    tiri["apmaksas_veids"] = veids
    return tiri, kludas


class PasutijumsKontrolieris:
    # ================================================================ P4.1
    @staticmethod
    @Auth.pieprasitLomu(LOMA_PIRCEJS)
    def izveidot():
        tiri, kludas = _parbaudit_piegades_datus(ievaddati())
        if kludas:
            return kludas_atbilde(kludas)

        with Sesija.begin() as s:
            groza_rindas = s.scalars(
                select(GrozaIeraksts).where(GrozaIeraksts.lietotaja_id == g.lietotajs.id)
                .order_by(GrozaIeraksts.preces_id)
            ).all()
            if not groza_rindas:
                return jsonify(kluda="Grozs ir tukšs."), 409

            veids = s.get(PiegadesVeids, tiri["piegades_veida_id"])
            if veids is None or not veids.aktivs:
                return kludas_atbilde({"piegades_veida_id": "Izvēlētais piegādes veids nav pieejams."})

            # 4. solis: preču rindas tiek bloķētas sakārtotā secībā (mazina strupceļu risku)
            preces = {
                p.id: p for p in s.scalars(
                    select(Prece).where(Prece.id.in_([r.preces_id for r in groza_rindas]))
                    .order_by(Prece.id).with_for_update()
                )
            }
            nepietiek = []
            for r in groza_rindas:
                p = preces[r.preces_id]
                if p.pieejams != "Jā" or p.pieejamais_daudzums < r.daudzums:
                    nepietiek.append(f"{p.nosaukums}: pieejami {p.pieejamais_daudzums if p.pieejams == 'Jā' else 0} gab.")
            if nepietiek:  # 5. solis: nekas vēl nav mainīts - transakcija beidzas bez izmaiņām
                return jsonify(
                    kluda="Dažu preču atlikums ir nepietiekams. Lūdzu, labojiet grozu.",
                    nepietiek=nepietiek,
                ), 409

            summa_bez = sum((noapalot(preces[r.preces_id].cena_bez_pvn * r.daudzums) for r in groza_rindas), Decimal("0"))
            summa_ar = sum((noapalot(preces[r.preces_id].cenaArPvn() * r.daudzums) for r in groza_rindas), Decimal("0"))
            tagad = _tagad()
            termins_h = Konfiguracija.iegutInt("apmaksas_termins_h", 24)

            pasutijums = Pasutijums(
                numurs="T" + secrets.token_hex(5),  # pagaidu; īsto piešķir pēc id
                lietotaja_id=g.lietotajs.id,
                izveidots=tagad,
                statuss=GAIDA_APMAKSU,
                piegades_veida_id=veids.id,
                piegades_izmaksas=veids.izmaksas,
                sanemejs=tiri["sanemejs"],
                talrunis=tiri["talrunis"],
                adrese=f"{tiri['adrese_iela']}, {tiri['adrese_pilseta']}, {tiri['adrese_indekss']}",
                apmaksas_veids=tiri["apmaksas_veids"],
                summa_bez_pvn=summa_bez,
                pvn_summa=summa_ar - summa_bez,
                kopsumma=summa_ar + veids.izmaksas,
                apmaksas_termins=tagad + timedelta(hours=termins_h),
                manuala_apstrade=False,
            )
            s.add(pasutijums)
            s.flush()
            pasutijums.numurs = f"{tagad.year}-{pasutijums.id:06d}"  # GGGG-NNNNNN

            for r in groza_rindas:
                p = preces[r.preces_id]
                s.add(PasutijumaRinda(pasutijuma_id=pasutijums.id, preces_id=p.id, daudzums=r.daudzums,
                                      cena_bez_pvn=p.cena_bez_pvn, pvn_likme=p.pvn_likme))
                p.rezervets += r.daudzums  # rinda ir bloķēta - pārpārdošana nav iespējama
            GrozaIeraksts.iztuksot(s, g.lietotajs.id)
            Zurnals.ierakstit("pircejs", "pasutijums", pasutijums.id, "izveide",
                              f"{pasutijums.numurs}; {pasutijums.kopsumma} EUR", s=s)
            numurs, kopsumma, pid = pasutijums.numurs, pasutijums.kopsumma, pasutijums.id
        # COMMIT notiek bloka beigās (6. solis)

        sutitPazinojumu(pid, "pasutijums_apstiprinats")                      # 7. solis
        url = uzsaktApmaksu(numurs, kopsumma, tiri["apmaksas_veids"], pid)  # P5.1
        return jsonify(
            zina=f"Pasūtījums {numurs} izveidots.",
            numurs=numurs,
            apmaksas_url=url,
            pec=url or f"/apmaksa/rezultats?numurs={numurs}&kluda=1",
        ), 201

    # ================================================================ P5.1 atkārtota apmaksa
    @staticmethod
    @Auth.pieprasitLomu(LOMA_PIRCEJS)
    def apmaksat(numurs: str):
        with Sesija() as s:
            p = _ieladet_savu(s, numurs)
            if p is None:
                return jsonify(kluda="Pasūtījums nav atrasts."), 404
            if p.statuss != GAIDA_APMAKSU:
                return jsonify(kluda=f"Pasūtījumu nav iespējams apmaksāt: statuss \"{p.statuss}\"."), 409
            dati = (p.numurs, p.kopsumma, p.apmaksas_veids, p.id)
        url = uzsaktApmaksu(*dati)
        if url is None:
            return jsonify(kluda=APMAKSA_NAV_PIEEJAMA), 503
        return jsonify(apmaksas_url=url, pec=url)

    # ================================================================ P4.2
    @staticmethod
    @Auth.pieprasitLomu(LOMA_PIRCEJS)
    def atcelt(numurs: str):
        with Sesija.begin() as s:
            p = _ieladet_savu(s, numurs, bloket=True)
            if p is None:
                return jsonify(kluda="Pasūtījums nav atrasts."), 404
            if p.statuss not in ATCELAMI_STATUSI:
                return jsonify(
                    kluda=f"Pasūtījumu statusā \"{STATUSU_TEKSTI[p.statuss]}\" atcelt vairs nav iespējams, "
                          "jo tas jau ir nodots piegādei vai noslēgts."
                ), 409
            atmaksas_id = atceltPasutijumu(s, p, "pircejs", "atcēla pircējs")
            pid, summa = p.id, p.kopsumma

        atmaksa = ""
        if atmaksas_id:
            if veiktAtmaksu(pid, atmaksas_id, summa):
                atmaksa = f"Samaksātā summa {_eur(summa)} tiks atmaksāta."
            else:
                atmaksa = "Atmaksu veiks veikala administrācija."
        sutitPazinojumu(pid, "pasutijums_atcelts", {"iemesls": "atcelts pēc Jūsu pieprasījuma", "atmaksa": atmaksa})
        return jsonify(zina=("Pasūtījums atcelts. " + atmaksa).strip())

    # ================================================================ L08
    @staticmethod
    def lapaNoformet():
        if g.get("lietotajs") is None:
            return redirect(url_for("lietotaji_lapas.lapaPieslegties", atpakal="/noformet"))
        if g.lietotajs.loma != LOMA_PIRCEJS:
            abort(403)
        with Sesija() as s:
            grozs = GrozaIeraksts.saturs(s, g.lietotajs.id, None)
            veidi = s.scalars(
                select(PiegadesVeids).where(PiegadesVeids.aktivs.is_(True)).order_by(PiegadesVeids.izmaksas)
            ).all()
        if not grozs["rindas"]:
            return redirect("/grozs")
        problemas = [r for r in grozs["rindas"] if not r["pieejams"] or r["daudzums"] > r["pieejamais_daudzums"]]
        return render_template(
            "noformet.html", grozs=grozs, veidi=[v.dati() for v in veidi],
            apmaksas_veidi=APMAKSAS_VEIDI, l=g.lietotajs, problemas=problemas,
        )

    # ================================================================ L12
    @staticmethod
    def lapaPasutijums(numurs: str):
        if g.get("lietotajs") is None:
            return redirect(url_for("lietotaji_lapas.lapaPieslegties", atpakal=request.path))
        with Sesija() as s:
            p = s.scalar(
                select(Pasutijums)
                .options(selectinload(Pasutijums.rindas).selectinload(PasutijumaRinda.prece),
                         selectinload(Pasutijums.piegades_veids), selectinload(Pasutijums.piegade),
                         selectinload(Pasutijums.maksajumi))
                .where(Pasutijums.numurs == numurs, Pasutijums.lietotaja_id == g.lietotajs.id)
            )
            if p is None:
                abort(404)  # cita pircēja pasūtījums netiek atklāts
            rindas = [
                {"kods": r.prece.kods, "nosaukums": r.prece.nosaukums, "daudzums": r.daudzums,
                 "cena_ar_pvn": r.cenaArPvn(), "summa": noapalot(r.cenaArPvn() * r.daudzums),
                 "attels": f"/api/preces/{r.prece.kods}/attels" if r.prece.attels else None}
                for r in p.rindas
            ]
            pedeja_apmaksa = max(
                (m for m in p.maksajumi if m.veids == "maksajums"), key=lambda m: m.sanemts, default=None
            )
            atmaksa = next((m for m in p.maksajumi if m.veids == "atmaksa"), None)
            return render_template(
                "pasutijums.html", p=p, rindas=rindas, statuss_teksts=STATUSU_TEKSTI[p.statuss],
                apmaksas_veids=APMAKSAS_VEIDI.get(p.apmaksas_veids), pedeja_apmaksa=pedeja_apmaksa,
                atmaksa=atmaksa, var_atcelt=p.statuss in ATCELAMI_STATUSI,
            )


bp = Blueprint("pasutijumi", __name__, url_prefix="/api/pasutijumi")
bp.add_url_rule("", view_func=PasutijumsKontrolieris.izveidot, methods=["POST"])
bp.add_url_rule("/<numurs>/apmaksa", view_func=PasutijumsKontrolieris.apmaksat, methods=["POST"])
bp.add_url_rule("/<numurs>/atcelt", view_func=PasutijumsKontrolieris.atcelt, methods=["POST"])

lapas = Blueprint("pasutijumi_lapas", __name__)
lapas.add_url_rule("/noformet", view_func=PasutijumsKontrolieris.lapaNoformet, methods=["GET"])
lapas.add_url_rule("/pasutijums/<numurs>", view_func=PasutijumsKontrolieris.lapaPasutijums, methods=["GET"])
