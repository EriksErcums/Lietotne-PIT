"""M7 "Preču pārvaldība" (PPA 2.1.7., 2.2.7.): P7.1 ievade, P7.2 labošana, P7.3 dzēšana,
logi L21 (preču saraksts) un L22 (preces forma ar attēla augšupielādi).
Visas darbības pieejamas tikai lomai "administrators" (K1).
"""
import io
import math
import re
import secrets
from decimal import Decimal, InvalidOperation
from pathlib import Path

from flask import Blueprint, abort, jsonify, render_template, request
from PIL import Image, UnidentifiedImageError
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.db import Sesija
from app.Kontrolieri.AdminKontrolieris import adminLapa
from app.Kontrolieri.KatalogsKontrolieris import kategorijuKoks
from app.Kontrolieri.Validacija import OBLIGATS, kludas_atbilde
from app.Modeli import GrozaIeraksts, Kategorija, Konfiguracija, Pasutijums, PasutijumaRinda, Prece
from app.Modeli.Lietotajs import LOMA_ADMINISTRATORS
from app.Servisi.Auth import Auth
from app.Servisi.Zurnals import Zurnals
from config.config import Config

KODS_RE = re.compile(r"^[A-Za-z0-9._-]{1,15}$")
MAX_ATTELS = 2 * 1024 * 1024          # P7.1: līdz 2 MB
ATLAUTIE_FORMATI = {"JPEG": ".jpg", "PNG": ".png"}
LAPAS_IZMERS = 50
# P7.3: dzēst nedrīkst, ja prece ir pasūtījumā ar kādu no šiem statusiem
DZESANU_BLOKE = ("Gaida apmaksu", "Apmaksāts", "Nosūtīts")
LAUKU_NOSAUKUMI = {
    "nosaukums": "nosaukums", "kategorijas_id": "kategorija", "apraksts": "apraksts",
    "cena_bez_pvn": "cena", "pvn_likme": "PVN", "atlikums": "atlikums", "pieejams": "pieejams",
}


def _attelu_dir() -> Path:
    d = Path(Config.STORAGE_DIREKTORIJA) / "preces"
    d.mkdir(parents=True, exist_ok=True)
    return d


def pvnLikmes() -> list[Decimal]:
    vertiba = Konfiguracija.iegut("pvn_likmes", "0,12,21") or "0,12,21"
    likmes = []
    for dala in vertiba.split(","):
        try:
            likmes.append(Decimal(dala.strip()))
        except InvalidOperation:
            pass
    return likmes or [Decimal("21")]


def _plakans_koks(mezgli, limenis=0) -> list[dict]:
    rez = []
    for k in mezgli:
        rez.append({"id": k["id"], "nosaukums": k["nosaukums"], "limenis": limenis})
        rez.extend(_plakans_koks(k["apakskategorijas"], limenis + 1))
    return rez


def _parbaudit_attelu(fails) -> tuple[bytes | None, str | None, str | None]:
    """P7.1 3. solis: tips pēc satura (Pillow), nevis pēc faila nosaukuma; izmērs ≤ 2 MB.
    Atgriež (saturs, paplašinājums, kļūda)."""
    if fails is None or not fails.filename:
        return None, None, None
    saturs = fails.read(MAX_ATTELS + 1)
    if len(saturs) > MAX_ATTELS:
        return None, None, "Attēls nedrīkst būt lielāks par 2 MB."
    try:
        with Image.open(io.BytesIO(saturs)) as att:
            formats = att.format
            att.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        return None, None, "Fails nav derīgs attēls. Atļautie formāti: JPG, PNG."
    if formats not in ATLAUTIE_FORMATI:
        return None, None, "Nepieļaujams attēla formāts. Atļautie formāti: JPG, PNG."
    return saturs, ATLAUTIE_FORMATI[formats], None


def _parbaudit_laukus(forma, jauna: bool) -> tuple[dict, dict]:
    """P7.1 2. solis: obligātie lauki, garumi, cena > 0, atlikums ≥ 0, PVN no saraksta."""
    kludas, tiri = {}, {}

    if jauna:
        kods = (forma.get("kods") or "").strip()
        if not kods:
            kludas["kods"] = OBLIGATS
        elif not KODS_RE.match(kods):
            kludas["kods"] = "Kods: līdz 15 simboliem - latīņu burti, cipari, punkts, defise vai pasvītra."
        tiri["kods"] = kods

    nosaukums = (forma.get("nosaukums") or "").strip()
    if not nosaukums:
        kludas["nosaukums"] = OBLIGATS
    elif len(nosaukums) > 100:
        kludas["nosaukums"] = "Nosaukums nedrīkst pārsniegt 100 simbolus."
    tiri["nosaukums"] = nosaukums

    apraksts = (forma.get("apraksts") or "").strip().replace("\r\n", "\n")
    if len(apraksts) > 2000:
        kludas["apraksts"] = f"Apraksts nedrīkst pārsniegt 2000 simbolus (pašlaik {len(apraksts)})."
    tiri["apraksts"] = apraksts or None

    try:
        tiri["kategorijas_id"] = int(forma.get("kategorijas_id"))
    except (TypeError, ValueError):
        kludas["kategorijas_id"] = "Izvēlieties kategoriju."

    cena_teksts = (forma.get("cena_bez_pvn") or "").strip().replace(",", ".")
    try:
        cena = Decimal(cena_teksts)
        if not cena.is_finite() or cena <= 0 or cena >= Decimal("100000000"):
            raise InvalidOperation
        if cena.as_tuple().exponent < -2:
            kludas["cena_bez_pvn"] = "Cenai var būt ne vairāk kā 2 zīmes aiz komata."
        tiri["cena_bez_pvn"] = cena.quantize(Decimal("0.01"))
    except InvalidOperation:
        kludas["cena_bez_pvn"] = OBLIGATS if not cena_teksts else "Cenai jābūt skaitlim, lielākam par 0."

    try:
        likme = Decimal((forma.get("pvn_likme") or "").strip())
        if likme not in pvnLikmes():
            raise InvalidOperation
        tiri["pvn_likme"] = likme
    except InvalidOperation:
        kludas["pvn_likme"] = "Izvēlieties PVN likmi no saraksta."

    atlikums_teksts = (forma.get("atlikums") or "").strip()
    if not re.fullmatch(r"\d{1,9}", atlikums_teksts):
        kludas["atlikums"] = OBLIGATS if not atlikums_teksts else "Atlikumam jābūt veselam skaitlim ≥ 0."
    else:
        tiri["atlikums"] = int(atlikums_teksts)

    pieejams = forma.get("pieejams", "Jā")
    if pieejams not in ("Jā", "Nē"):
        kludas["pieejams"] = "Nederīga vērtība."
    tiri["pieejams"] = pieejams
    return tiri, kludas


def _formatet(lauks: str, vertiba) -> str:
    if vertiba is None:
        return "-"
    s = str(vertiba)
    return s if len(s) <= 40 else s[:37] + "..."


class AdminPrecesKontrolieris:
    # ================================================================ P7.1
    @staticmethod
    @Auth.pieprasitLomu(LOMA_ADMINISTRATORS)
    def izveidot():
        tiri, kludas = _parbaudit_laukus(request.form, jauna=True)
        saturs, paplasinajums, kluda = _parbaudit_attelu(request.files.get("attels"))
        if kluda:
            kludas["attels"] = kluda
        if kludas:
            return kludas_atbilde(kludas)

        fails = None
        try:
            with Sesija.begin() as s:
                if s.get(Kategorija, tiri["kategorijas_id"]) is None:
                    return kludas_atbilde({"kategorijas_id": "Izvēlētā kategorija neeksistē."})
                if s.scalar(select(Prece.id).where(Prece.kods == tiri["kods"])):
                    return kludas_atbilde({"kods": "Prece ar šādu kodu jau eksistē."}, 409)
                if saturs:
                    fails = _attelu_dir() / f"{secrets.token_hex(16)}{paplasinajums}"
                    fails.write_bytes(saturs)
                prece = Prece(**tiri, rezervets=0, attels=f"preces/{fails.name}" if fails else None)
                s.add(prece)
                s.flush()
                Zurnals.ierakstit("administrators", "prece", prece.id, "prece_izveidota",
                                  f"{prece.kods}; {prece.nosaukums}", s=s)
        except IntegrityError:
            if fails:
                fails.unlink(missing_ok=True)
            return kludas_atbilde({"kods": "Prece ar šādu kodu jau eksistē."}, 409)
        except Exception:
            if fails:
                fails.unlink(missing_ok=True)
            raise
        return jsonify(zina="Prece saglabāta.", kods=tiri["kods"], pec="/admin/preces?saglabats=1"), 201

    # ================================================================ P7.2
    @staticmethod
    @Auth.pieprasitLomu(LOMA_ADMINISTRATORS)
    def labot(kods: str):
        tiri, kludas = _parbaudit_laukus(request.form, jauna=False)
        saturs, paplasinajums, kluda = _parbaudit_attelu(request.files.get("attels"))
        if kluda:
            kludas["attels"] = kluda
        if kludas:
            return kludas_atbilde(kludas)
        nonemt = request.form.get("nonemt_attelu") in ("1", "on", "true")

        jauns_fails, vecais_fails = None, None
        try:
            with Sesija.begin() as s:
                prece = s.scalar(select(Prece).where(Prece.kods == kods).with_for_update())
                if prece is None:
                    return jsonify(kluda="Prece nav atrasta."), 404
                if s.get(Kategorija, tiri["kategorijas_id"]) is None:
                    return kludas_atbilde({"kategorijas_id": "Izvēlētā kategorija neeksistē."})
                if tiri["atlikums"] < prece.rezervets:
                    return kludas_atbilde({"atlikums": f"Atlikums nevar būt mazāks par rezervēto daudzumu ({prece.rezervets} gab. neizpildītos pasūtījumos)."})

                izmainas = []
                for lauks, vertiba in tiri.items():  # kods netiek mainīts (P7.2)
                    if getattr(prece, lauks) != vertiba:
                        izmainas.append(f"{LAUKU_NOSAUKUMI[lauks]}: {_formatet(lauks, getattr(prece, lauks))} → {_formatet(lauks, vertiba)}")
                        setattr(prece, lauks, vertiba)

                if saturs or nonemt:
                    vecais_fails = prece.attels
                    if saturs:
                        jauns_fails = _attelu_dir() / f"{secrets.token_hex(16)}{paplasinajums}"
                        jauns_fails.write_bytes(saturs)
                        prece.attels = f"preces/{jauns_fails.name}"
                        izmainas.append("attēls nomainīts")
                    else:
                        prece.attels = None
                        izmainas.append("attēls noņemts")

                if izmainas:  # vecās un jaunās vērtības žurnālā (P7.2 2. solis)
                    Zurnals.ierakstit("administrators", "prece", prece.id, "prece_labota",
                                      "; ".join(izmainas)[:255], s=s)
        except Exception:
            if jauns_fails:
                jauns_fails.unlink(missing_ok=True)
            raise

        if vecais_fails:
            (_attelu_dir() / Path(vecais_fails).name).unlink(missing_ok=True)
        return jsonify(zina="Izmaiņas saglabātas." if izmainas else "Izmaiņu nav.",
                       pec="/admin/preces?saglabats=1")

    # ================================================================ P7.3
    @staticmethod
    @Auth.pieprasitLomu(LOMA_ADMINISTRATORS)
    def dzest(kods: str):
        dzesams_fails = None
        with Sesija.begin() as s:
            prece = s.scalar(select(Prece).where(Prece.kods == kods).with_for_update())
            if prece is None:
                return jsonify(kluda="Prece nav atrasta."), 404
            aktivi = s.scalar(
                select(func.count()).select_from(PasutijumaRinda).join(Pasutijums)
                .where(PasutijumaRinda.preces_id == prece.id, Pasutijums.statuss.in_(DZESANU_BLOKE))
            )
            if aktivi:
                return jsonify(
                    kluda=f"Preci nevar dzēst: tā ir iekļauta {aktivi} neizpildītos pasūtījumos "
                          "(gaida apmaksu, apmaksāti vai ceļā)."
                ), 409
            vesturiska = s.scalar(select(func.count()).select_from(PasutijumaRinda)
                                  .where(PasutijumaRinda.preces_id == prece.id))
            s.execute(delete(GrozaIeraksts).where(GrozaIeraksts.preces_id == prece.id))
            if vesturiska:
                prece.pieejams = "Nē"
                zina = "Prece ir iekļauta vēsturiskos pasūtījumos, tāpēc tā netika dzēsta, bet atzīmēta kā nepieejama."
                Zurnals.ierakstit("administrators", "prece", prece.id, "prece_nepieejama", f"{prece.kods}; P7.3", s=s)
            else:
                dzesams_fails = prece.attels
                Zurnals.ierakstit("administrators", "prece", prece.id, "prece_dzesta",
                                  f"{prece.kods}; {prece.nosaukums}", s=s)
                s.delete(prece)
                zina = "Prece dzēsta."
        if dzesams_fails:
            (_attelu_dir() / Path(dzesams_fails).name).unlink(missing_ok=True)
        return jsonify(zina=zina)

    # ================================================================ L21
    @staticmethod
    @adminLapa
    def lapaSaraksts():
        q = (request.args.get("q") or "").strip()[:50]
        try:
            kategorijas_id = int(request.args.get("kategorija") or 0) or None
        except ValueError:
            kategorijas_id = None
        try:
            lapa = max(1, int(request.args.get("lapa", 1)))
        except ValueError:
            lapa = 1

        nosacijumi = []
        if q:
            nosacijumi.append(or_(Prece.nosaukums.contains(q, autoescape=True),
                                  Prece.kods.contains(q, autoescape=True)))
        if kategorijas_id:
            nosacijumi.append(Prece.kategorijas_id == kategorijas_id)

        with Sesija() as s:
            kopa = s.scalar(select(func.count()).select_from(Prece).where(*nosacijumi))
            preces = s.scalars(
                select(Prece).options(selectinload(Prece.kategorija)).where(*nosacijumi)
                .order_by(Prece.nosaukums, Prece.id).limit(LAPAS_IZMERS).offset((lapa - 1) * LAPAS_IZMERS)
            ).all()
            rindas = [
                {**p.dati(detalizeti=True), "kategorija": p.kategorija.nosaukums, "atlikums": p.atlikums,
                 "rezervets": p.rezervets, "pieejams": p.pieejams}
                for p in preces
            ]
        return render_template(
            "admin/preces.html", rindas=rindas, kopa=kopa, lapa=lapa,
            lapu_skaits=max(1, math.ceil(kopa / LAPAS_IZMERS)), q=q, kategorijas_id=kategorijas_id,
            kategorijas=_plakans_koks(kategorijuKoks()),
        )

    # ================================================================ L22
    @staticmethod
    @adminLapa
    def lapaForma(kods: str | None = None):
        prece = None
        if kods is not None:
            with Sesija() as s:
                p = s.scalar(select(Prece).where(Prece.kods == kods))
                if p is None:
                    abort(404)
                prece = {**p.dati(detalizeti=True), "atlikums": p.atlikums, "rezervets": p.rezervets,
                         "pieejams": p.pieejams, "kategorijas_id": p.kategorijas_id}
        return render_template(
            "admin/prece_forma.html", prece=prece,
            kategorijas=_plakans_koks(kategorijuKoks()), pvn_likmes=pvnLikmes(),
        )


bp = Blueprint("admin_preces", __name__, url_prefix="/api/admin/preces")
bp.add_url_rule("", view_func=AdminPrecesKontrolieris.izveidot, methods=["POST"])
bp.add_url_rule("/<kods>", view_func=AdminPrecesKontrolieris.labot, methods=["POST"])
bp.add_url_rule("/<kods>", view_func=AdminPrecesKontrolieris.dzest, methods=["DELETE"])

lapas = Blueprint("admin_preces_lapas", __name__, url_prefix="/admin/preces")
lapas.add_url_rule("", view_func=AdminPrecesKontrolieris.lapaSaraksts, methods=["GET"])
lapas.add_url_rule("/jauna", view_func=AdminPrecesKontrolieris.lapaForma, methods=["GET"])
lapas.add_url_rule("/<kods>/labot", view_func=AdminPrecesKontrolieris.lapaForma, methods=["GET"])
