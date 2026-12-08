"""M3 "Pirkumu grozs" (PPA 2.1.3., 2.2.3.): P3.1 pievienošana, P3.2 labošana.

Grozs tiek glabāts DB: pieslēgtam pircējam pēc lietotaja_id,
nereģistrētam lietotājam pēc sesijas_id.
"""
from flask import Blueprint, g, jsonify, render_template
from sqlalchemy import delete, select, update

from app.db import Sesija
from app.Kontrolieri.Validacija import ievaddati, kludas_atbilde
from app.Modeli import GrozaIeraksts, Prece
from app.Modeli.GrozaIeraksts import MAX_DAUDZUMS
from app.Servisi.Auth import Auth


def _identifikators() -> tuple[int | None, str | None]:
    if g.get("lietotajs") is not None:
        return g.lietotajs.id, None
    return None, Auth.sesijasId()


def _daudzums(dati: dict, atlaut_nulli: bool) -> int | None:
    try:
        n = int(dati.get("daudzums", 1 if not atlaut_nulli else None))
    except (TypeError, ValueError):
        return None
    apaksa = 0 if atlaut_nulli else 1
    return n if apaksa <= n <= MAX_DAUDZUMS else None


def _parsniedz(prece: Prece, kopejais: int):
    return kludas_atbilde(
        {"daudzums": f"Pieprasītais daudzums pārsniedz atlikumu. Pieejams: {prece.pieejamais_daudzums} gab."},
        409,
    )


class GrozsKontrolieris:
    # ------------------------------------------------------------ L04 (HTML)
    @staticmethod
    def lapaGrozs():
        lietotaja_id, sesijas_id = _identifikators()
        with Sesija() as s:
            grozs = GrozaIeraksts.saturs(s, lietotaja_id, sesijas_id)
        return render_template("grozs.html", grozs=grozs)

    # ------------------------------------------------------------ API
    @staticmethod
    def saturs():
        lietotaja_id, sesijas_id = _identifikators()
        with Sesija() as s:
            return jsonify(grozs=GrozaIeraksts.saturs(s, lietotaja_id, sesijas_id))

    # ------------------------------------------------------------ P3.1
    @staticmethod
    def pievienot():
        dati = ievaddati()
        kods = str(dati.get("kods") or "").strip()
        n = _daudzums(dati, atlaut_nulli=False)
        if not kods:
            return kludas_atbilde({"kods": "Nav norādīta prece."})
        if n is None:
            return kludas_atbilde({"daudzums": f"Daudzumam jābūt veselam skaitlim no 1 līdz {MAX_DAUDZUMS}."})

        lietotaja_id, sesijas_id = _identifikators()
        with Sesija.begin() as s:
            prece = s.scalar(select(Prece).where(Prece.kods == kods))
            if prece is None or prece.pieejams != "Jā":
                return jsonify(kluda="Prece nav pieejama."), 404

            esosais = s.scalar(
                select(GrozaIeraksts).where(
                    GrozaIeraksts.filtrs(lietotaja_id, sesijas_id),
                    GrozaIeraksts.preces_id == prece.id,
                )
            )
            kopejais = n + (esosais.daudzums if esosais else 0)
            if kopejais > prece.pieejamais_daudzums or kopejais > MAX_DAUDZUMS:
                return _parsniedz(prece, kopejais)

            if esosais:
                s.execute(
                    update(GrozaIeraksts)
                    .where(GrozaIeraksts.id == esosais.id)
                    .values(daudzums=GrozaIeraksts.daudzums + n)
                )
            else:
                s.add(
                    GrozaIeraksts(
                        lietotaja_id=lietotaja_id, sesijas_id=sesijas_id,
                        preces_id=prece.id, daudzums=n,
                    )
                )
            s.flush()
            s.expire_all()
            grozs = GrozaIeraksts.saturs(s, lietotaja_id, sesijas_id)

        return jsonify(zina="Prece pievienota grozam.", grozs=grozs), 201

    # ------------------------------------------------------------ P3.2
    @staticmethod
    def mainit(kods: str):
        n = _daudzums(ievaddati(), atlaut_nulli=True)
        if n is None:
            return kludas_atbilde({"daudzums": f"Daudzumam jābūt veselam skaitlim no 0 līdz {MAX_DAUDZUMS}."})
        return GrozsKontrolieris._iestatit(kods, n)

    @staticmethod
    def nonemt(kods: str):
        return GrozsKontrolieris._iestatit(kods, 0)

    @staticmethod
    def _iestatit(kods: str, n: int):
        lietotaja_id, sesijas_id = _identifikators()
        with Sesija.begin() as s:
            prece = s.scalar(select(Prece).where(Prece.kods == kods))
            ieraksts = None
            if prece is not None:
                ieraksts = s.scalar(
                    select(GrozaIeraksts).where(
                        GrozaIeraksts.filtrs(lietotaja_id, sesijas_id),
                        GrozaIeraksts.preces_id == prece.id,
                    )
                )
            if ieraksts is None:
                return jsonify(kluda="Šīs preces grozā nav."), 404

            if n == 0:
                s.execute(delete(GrozaIeraksts).where(GrozaIeraksts.id == ieraksts.id))
                zina = "Prece izņemta no groza."
            else:
                if prece.pieejams != "Jā":
                    return jsonify(kluda="Prece vairs nav pieejama."), 409
                if n > prece.pieejamais_daudzums:
                    return _parsniedz(prece, n)
                s.execute(
                    update(GrozaIeraksts).where(GrozaIeraksts.id == ieraksts.id).values(daudzums=n)
                )
                zina = "Daudzums mainīts."
            s.expire_all()
            grozs = GrozaIeraksts.saturs(s, lietotaja_id, sesijas_id)
        return jsonify(zina=zina, grozs=grozs)


bp = Blueprint("grozs", __name__, url_prefix="/api/grozs")
bp.add_url_rule("", view_func=GrozsKontrolieris.saturs, methods=["GET"])
bp.add_url_rule("", view_func=GrozsKontrolieris.pievienot, methods=["POST"])
bp.add_url_rule("/<kods>", view_func=GrozsKontrolieris.mainit, methods=["PATCH"])
bp.add_url_rule("/<kods>", view_func=GrozsKontrolieris.nonemt, methods=["DELETE"])

lapas = Blueprint("grozs_lapas", __name__)
lapas.add_url_rule("/grozs", view_func=GrozsKontrolieris.lapaGrozs, methods=["GET"])
