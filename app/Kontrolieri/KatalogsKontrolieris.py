"""M2 "Preču katalogs" (PPA 2.1.2., 2.2.2.): P2.1 pārlūkošana, P2.2 meklēšana.

Pieejams arī nereģistrētiem lietotājiem. Viena un tā pati atlase
(atlasitPreces) tiek izmantota JSON API un HTML logiem L01-L03.
"""
import math
from decimal import Decimal, InvalidOperation
from pathlib import Path

from flask import Blueprint, abort, jsonify, render_template, request, send_file
from sqlalchemy import func, or_, select

from app.db import Sesija
from app.Kontrolieri.Validacija import kludas_atbilde
from app.Modeli import Kategorija, Konfiguracija, Prece
from config.config import Config

# Cena ar PVN SQL izteiksmē - tā pati formula kā Prece.cenaArPvn()
CENA_AR_PVN = func.round(Prece.cena_bez_pvn * (1 + Prece.pvn_likme / 100), 2)

# Kārtošana tikai no atļauto vērtību vārdnīcas (PPA 2.2.2. P2.1 3. solis)
KARTOSANA = {
    "nosaukums": (Prece.nosaukums.asc(), Prece.id.asc()),
    "cena_augosi": (CENA_AR_PVN.asc(), Prece.id.asc()),
    "cena_dilstosi": (CENA_AR_PVN.desc(), Prece.id.asc()),
}
KARTOSANAS_NOSAUKUMI = {
    "nosaukums": "Pēc nosaukuma",
    "cena_augosi": "Cena augoši",
    "cena_dilstosi": "Cena dilstoši",
}


def _decimal(vertiba: str | None) -> Decimal | None:
    if vertiba in (None, ""):
        return None
    try:
        d = Decimal(vertiba.replace(",", "."))
    except (InvalidOperation, AttributeError):
        raise ValueError
    if not d.is_finite():
        raise ValueError
    return d


def _pectecu_kategorijas(s, kategorijas_id: int) -> list[int]:
    """Kategorija un visas tās apakškategorijas (koks tiek ielādēts vienā vaicājumā)."""
    berni: dict[int | None, list[int]] = {}
    for kid, vid in s.execute(select(Kategorija.id, Kategorija.virskategorijas_id)):
        berni.setdefault(vid, []).append(kid)
    rezultats, rinda = [], [kategorijas_id]
    while rinda:
        k = rinda.pop()
        if k in rezultats:
            continue
        rezultats.append(k)
        rinda.extend(berni.get(k, []))
    return rezultats


def kategorijuKoks() -> list[dict]:
    """Kategoriju koks izvēlnei (L01), sakārtots pēc kartas_nr."""
    with Sesija() as s:
        visas = s.scalars(select(Kategorija).order_by(Kategorija.kartas_nr, Kategorija.nosaukums)).all()
    mezgli = {k.id: {**k.dati(), "apakskategorijas": []} for k in visas}
    koks = []
    for k in visas:
        if k.virskategorijas_id and k.virskategorijas_id in mezgli:
            mezgli[k.virskategorijas_id]["apakskategorijas"].append(mezgli[k.id])
        else:
            koks.append(mezgli[k.id])
    return koks


def atlasitPreces(arg) -> tuple[dict | None, dict | None, int]:
    """P2.1 + P2.2 atlase. Atgriež (dati, kļūdas, HTTP statuss)."""
    kludas: dict[str, str] = {}

    kartot = arg.get("kartot", "nosaukums")
    if kartot not in KARTOSANA:
        kartot = "nosaukums"

    try:
        lapa = max(1, int(arg.get("lapa", 1)))
    except ValueError:
        lapa = 1

    teksts = (arg.get("q") or "").strip()
    if teksts and not 2 <= len(teksts) <= 50:
        kludas["q"] = "Meklējamajam tekstam jābūt 2-50 simbolus garam."

    try:
        cena_no = _decimal(arg.get("cena_no"))
        cena_lidz = _decimal(arg.get("cena_lidz"))
        if (cena_no is not None and cena_no < 0) or (cena_lidz is not None and cena_lidz < 0):
            raise ValueError
        if cena_no is not None and cena_lidz is not None and cena_no > cena_lidz:
            kludas["cena"] = "Cena \"no\" nedrīkst būt lielāka par cenu \"līdz\"."
    except ValueError:
        kludas["cena"] = "Cenu diapazons nav korekts: abām vērtībām jābūt ≥ 0."
        cena_no = cena_lidz = None

    try:
        kategorijas_id = int(arg["kategorija"]) if arg.get("kategorija") else None
    except ValueError:
        kludas["kategorija"] = "Nezināma kategorija."
        kategorijas_id = None

    if kludas:
        return None, kludas, 400

    lapas_izmers = Konfiguracija.iegutInt("lapas_izmers", 20)
    nosacijumi = [Prece.pieejams == "Jā"]
    kategorija = None

    with Sesija() as s:
        if kategorijas_id is not None:
            kat = s.get(Kategorija, kategorijas_id)
            if kat is None:
                return None, {"kategorija": "Nezināma kategorija."}, 404
            kategorija = kat.dati()
            nosacijumi.append(Prece.kategorijas_id.in_(_pectecu_kategorijas(s, kategorijas_id)))
        if teksts:
            nosacijumi.append(
                or_(
                    Prece.nosaukums.contains(teksts, autoescape=True),
                    Prece.apraksts.contains(teksts, autoescape=True),
                )
            )
        if cena_no is not None:
            nosacijumi.append(CENA_AR_PVN >= cena_no)
        if cena_lidz is not None:
            nosacijumi.append(CENA_AR_PVN <= cena_lidz)

        kopa = s.scalar(select(func.count()).select_from(Prece).where(*nosacijumi))
        preces = s.scalars(
            select(Prece)
            .where(*nosacijumi)
            .order_by(*KARTOSANA[kartot])
            .limit(lapas_izmers)
            .offset((lapa - 1) * lapas_izmers)
        ).all()

    dati = {
        "preces": [p.dati() for p in preces],
        "lapa": lapa,
        "lapu_skaits": max(1, math.ceil(kopa / lapas_izmers)),
        "kopa": kopa,
        "kartot": kartot,
        "kategorija": kategorija,
    }
    if kopa == 0:
        dati["zina"] = "Nekas netika atrasts" if teksts else "Šajā kategorijā preču nav"
    return dati, None, 200


def atrastPreci(kods: str) -> dict | None:
    with Sesija() as s:
        p = s.scalar(select(Prece).where(Prece.kods == kods, Prece.pieejams == "Jā"))
        if p is None:
            return None
        dati = p.dati(detalizeti=True)
        dati["kategorija"] = p.kategorija.dati()
    return dati


class KatalogsKontrolieris:
    # ================================================================ JSON API
    @staticmethod
    def kategorijas():
        return jsonify(kategorijas=kategorijuKoks())

    @staticmethod
    def saraksts():
        dati, kludas, statuss = atlasitPreces(request.args)
        if kludas:
            return kludas_atbilde(kludas, statuss)
        return jsonify(dati)

    @staticmethod
    def prece(kods: str):
        dati = atrastPreci(kods)
        if dati is None:
            return jsonify(kluda="Prece nav atrasta."), 404
        return jsonify(prece=dati)

    @staticmethod
    def attels(kods: str):
        """Atdod preces attēlu, pārbaudot ceļu (direktoriju šķērsošanas aizsardzība, PPA 2.3.6.)."""
        with Sesija() as s:
            cels = s.scalar(select(Prece.attels).where(Prece.kods == kods))
        if not cels:
            abort(404)
        bazes = (Path(Config.STORAGE_DIREKTORIJA) / "preces").resolve()
        fails = (bazes / Path(cels).name).resolve()
        if fails.parent != bazes or not fails.is_file():
            abort(404)
        return send_file(fails, max_age=86400)

    # ================================================================ HTML logi
    @staticmethod
    def lapaSakums():
        """L01 Sākumlapa: kategorijas un pirmās preces piedāvājumā."""
        dati, _, _ = atlasitPreces({})
        return render_template("sakums.html", preces=dati["preces"][:8])

    @staticmethod
    def lapaSaraksts():
        """L02 Preču saraksts ar filtriem, kārtošanu un lapošanu (P2.1, P2.2)."""
        dati, kludas, statuss = atlasitPreces(request.args)
        return render_template(
            "preces.html",
            dati=dati,
            kludas=kludas or {},
            kartosana=KARTOSANAS_NOSAUKUMI,
            arg=request.args,
        ), (200 if not kludas else statuss)

    @staticmethod
    def lapaPrece(kods: str):
        """L03 Preces kartīte."""
        dati = atrastPreci(kods)
        if dati is None:
            abort(404, "Prece nav atrasta vai vairs nav pieejama.")
        return render_template("prece.html", prece=dati)


bp = Blueprint("katalogs", __name__, url_prefix="/api")
bp.add_url_rule("/kategorijas", view_func=KatalogsKontrolieris.kategorijas, methods=["GET"])
bp.add_url_rule("/preces", view_func=KatalogsKontrolieris.saraksts, methods=["GET"])
bp.add_url_rule("/preces/<kods>", view_func=KatalogsKontrolieris.prece, methods=["GET"])
bp.add_url_rule("/preces/<kods>/attels", view_func=KatalogsKontrolieris.attels, methods=["GET"])

lapas = Blueprint("katalogs_lapas", __name__)
lapas.add_url_rule("/", view_func=KatalogsKontrolieris.lapaSakums, methods=["GET"])
lapas.add_url_rule("/preces", view_func=KatalogsKontrolieris.lapaSaraksts, methods=["GET"])
lapas.add_url_rule("/prece/<kods>", view_func=KatalogsKontrolieris.lapaPrece, methods=["GET"])
