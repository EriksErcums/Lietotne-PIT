"""M6 "Piegāde" - vienkāršotā versija (PPA 2.1.6., 2.2.6. ar izmaiņu pieprasījumu).

Ārējs piegādātāja API un izsekošanas numuri netiek izmantoti:
  - K4 apmaksātus pasūtījumus nodod piegādei: statuss "Nosūtīts" (pircējam -
    "Pasūtījums ir ceļā"), preču atlikums tiek samazināts (P6.1 3. solis);
  - pircējs logā L12 nospiež "Pasūtījums saņemts": statuss "Piegādāts" (P6.2).
"""
import logging

from flask import Blueprint, g, jsonify
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.db import Sesija
from app.Kontrolieri.PasutijumsKontrolieris import sutitPazinojumu
from app.Modeli import Pasutijums, Piegade, Prece
from app.Modeli.Lietotajs import LOMA_PIRCEJS
from app.Modeli.Pasutijums import APMAKSATS, NOSUTITS, PIEGADATS, STATUSU_TEKSTI
from app.Servisi.Auth import Auth
from app.Servisi.Zurnals import Zurnals

log = logging.getLogger("lietotne.piegade")


def nodotPiegadei() -> int:
    """P6.1 (K4): apmaksātie pasūtījumi ar piegādi "pieprasita" tiek nosūtīti.
    Katrs pasūtījums - atsevišķā transakcijā. Atgriež nosūtīto skaitu."""
    with Sesija() as s:
        ids = s.scalars(
            select(Piegade.pasutijuma_id).where(Piegade.statuss == "pieprasita").order_by(Piegade.id)
        ).all()

    nosutiti = 0
    for pid in ids:
        with Sesija.begin() as s:
            p = s.scalar(
                select(Pasutijums).options(selectinload(Pasutijums.rindas), selectinload(Pasutijums.piegade))
                .where(Pasutijums.id == pid).with_for_update()
            )
            if p is None or p.statuss != APMAKSATS or p.piegade is None or p.piegade.statuss != "pieprasita":
                continue  # starplaikā atcelts vai jau apstrādāts
            for r in p.rindas:  # rezervētais kļūst par izsniegto
                s.execute(
                    update(Prece).where(Prece.id == r.preces_id)
                    .values(atlikums=Prece.atlikums - r.daudzums, rezervets=Prece.rezervets - r.daudzums)
                )
            p.mainitStatusu(NOSUTITS)
            p.piegade.statuss = "nosutita"
            p.piegade.meginajumi += 1
            Zurnals.ierakstit("sistema", "pasutijums", p.id, "statuss_nosutits", s=s)
        sutitPazinojumu(pid, "pasutijums_nosutits")
        nosutiti += 1
    return nosutiti


class PiegadeKontrolieris:
    # ================================================================ P6.2 (pircēja apstiprinājums)
    @staticmethod
    @Auth.pieprasitLomu(LOMA_PIRCEJS)
    def sanemts(numurs: str):
        with Sesija.begin() as s:
            p = s.scalar(
                select(Pasutijums).options(selectinload(Pasutijums.piegade))
                .where(Pasutijums.numurs == numurs, Pasutijums.lietotaja_id == g.lietotajs.id)
                .with_for_update()
            )
            if p is None:
                return jsonify(kluda="Pasūtījums nav atrasts."), 404
            if p.statuss != NOSUTITS:
                return jsonify(
                    kluda=f"Saņemšanu var atzīmēt tikai pasūtījumam, kas ir ceļā (pašlaik: {STATUSU_TEKSTI[p.statuss]})."
                ), 409
            p.mainitStatusu(PIEGADATS)
            if p.piegade is not None:
                p.piegade.statuss = "piegadata"
            Zurnals.ierakstit("pircejs", "pasutijums", p.id, "statuss_piegadats", "pircējs apstiprināja saņemšanu", s=s)
            pid = p.id
        sutitPazinojumu(pid, "pasutijums_piegadats")
        return jsonify(zina="Paldies! Pasūtījums atzīmēts kā saņemts.")


bp = Blueprint("piegade", __name__, url_prefix="/api/pasutijumi")
bp.add_url_rule("/<numurs>/sanemts", view_func=PiegadeKontrolieris.sanemts, methods=["POST"])
