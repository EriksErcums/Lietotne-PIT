"""M5 "Apmaksa" (PPA 2.1.5., 2.2.5.): P5.2 apmaksas rezultāta apstrāde un logs L10.

Galapunktam POST /api/apmaksa/rezultats netiek izmantota sesija un CSRF žetons
(wsgi.py AREJIE_GALAPUNKTI) - ziņojuma autentiskumu pārbauda HMAC paraksts.
"""
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, g, jsonify, redirect, render_template, request, url_for
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.Adapteri.Paraksts import parbaudit
from app.db import Sesija
from app.Kontrolieri.PasutijumsKontrolieris import sutitPazinojumu
from app.Modeli import Maksajums, Pasutijums, Piegade
from app.Modeli.Pasutijums import APMAKSATS, GAIDA_APMAKSU
from app.Servisi.Limitators import Limitators
from app.Servisi.Zurnals import Zurnals

REZULTATI = {"success": "veiksmigs", "failed": "neveiksmigs", "cancelled": "atcelts"}


class ApmaksaKontrolieris:
    # ================================================================ P5.2
    @staticmethod
    def rezultats():
        dati = request.get_json(silent=True)
        if not isinstance(dati, dict) or not parbaudit(dati):
            # nederīga paraksta pieprasījumi tiek ierobežoti atsevišķi (PPS 3.2.2.)
            atlauts, sekundes = Limitators.parbaudit("nederigs_paraksts", g.klienta_ip)
            Zurnals.ierakstit("apmaksa", "maksajums", None, "nederigs_paraksts", "P5.2")
            if not atlauts:
                return Limitators.atbilde429(sekundes)
            return jsonify(kluda="Nederīgs paraksts."), 400

        numurs = str(dati.get("order_id", ""))
        arejais_id = str(dati.get("payment_id", ""))[:64]
        rezultats = REZULTATI.get(dati.get("status"))
        try:
            summa = Decimal(str(dati.get("amount")))
        except InvalidOperation:
            summa = None
        if not arejais_id or rezultats is None or summa is None:
            return jsonify(kluda="Nepilnīgs ziņojums."), 400

        try:
            with Sesija.begin() as s:
                # atkārtots tā paša maksājuma paziņojums netiek apstrādāts vēlreiz
                if s.scalar(select(Maksajums.id).where(Maksajums.arejais_id == arejais_id)):
                    return jsonify(zina="Jau apstrādāts."), 200

                p = s.scalar(
                    select(Pasutijums).options(selectinload(Pasutijums.piegades_veids))
                    .where(Pasutijums.numurs == numurs).with_for_update()
                )
                if p is None:
                    Zurnals.ierakstit("apmaksa", "pasutijums", None, "nezinams_pasutijums", numurs[:100], s=s)
                    return jsonify(kluda="Nezināms pasūtījums."), 404

                if rezultats == "veiksmigs" and summa != p.kopsumma:
                    Zurnals.ierakstit("apmaksa", "pasutijums", p.id, "summa_nesakrit",
                                      f"saņemts {summa}, sagaidīts {p.kopsumma}", s=s)
                    return jsonify(kluda="Summa nesakrīt ar pasūtījuma kopsummu."), 400

                s.add(Maksajums(pasutijuma_id=p.id, arejais_id=arejais_id, veids="maksajums",
                                summa=summa, rezultats=rezultats))

                if rezultats != "veiksmigs":
                    # statuss nemainās - pircējs var apmaksu atkārtot (P5.2 6. solis)
                    Zurnals.ierakstit("apmaksa", "pasutijums", p.id, f"apmaksa_{rezultats}", s=s)
                    return jsonify(zina="Apstrādāts."), 200

                if p.statuss != GAIDA_APMAKSU:
                    # nauda saņemta, bet pasūtījums jau atcelts (piem., 24 h termiņš) - vajag cilvēku
                    p.manuala_apstrade = True
                    Zurnals.ierakstit("apmaksa", "pasutijums", p.id, "apmaksa_neaktivam",
                                      f"statuss {p.statuss}; nepieciešama atmaksa", s=s)
                    return jsonify(zina="Apstrādāts."), 200

                p.mainitStatusu(APMAKSATS)
                s.add(Piegade(pasutijuma_id=p.id, piegadataja_id=p.piegades_veids.piegadataja_id,
                              statuss="pieprasita", meginajumi=0))
                Zurnals.ierakstit("apmaksa", "pasutijums", p.id, "statuss_apmaksats", f"{summa} EUR", s=s)
                pid = p.id
        except IntegrityError:  # paralēls tā paša paziņojuma apstrādes mēģinājums
            return jsonify(zina="Jau apstrādāts."), 200

        sutitPazinojumu(pid, "apmaksa_sanemta")
        return jsonify(zina="Apstrādāts."), 200

    # ================================================================ L10
    @staticmethod
    def lapaRezultats():
        numurs = request.args.get("numurs", "")
        if g.get("lietotajs") is None:
            return redirect(url_for("lietotaji_lapas.lapaPieslegties", atpakal=request.full_path))
        with Sesija() as s:
            p = s.scalar(
                select(Pasutijums).options(selectinload(Pasutijums.maksajumi))
                .where(Pasutijums.numurs == numurs, Pasutijums.lietotaja_id == g.lietotajs.id)
            )
            if p is None:
                abort(404)
            pedeja = max((m for m in p.maksajumi if m.veids == "maksajums"),
                         key=lambda m: (m.sanemts, m.id), default=None)
            return render_template(
                "apmaksas_rezultats.html", p=p, pedeja=pedeja,
                nav_pieejama=request.args.get("kluda") == "1" and p.statuss == GAIDA_APMAKSU,
            )


bp = Blueprint("apmaksa", __name__, url_prefix="/api/apmaksa")
bp.add_url_rule("/rezultats", view_func=ApmaksaKontrolieris.rezultats, methods=["POST"])

lapas = Blueprint("apmaksa_lapas", __name__)
lapas.add_url_rule("/apmaksa/rezultats", view_func=ApmaksaKontrolieris.lapaRezultats, methods=["GET"])
