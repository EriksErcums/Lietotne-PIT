"""Administrēšanas sākumlogs L20 (PPA 35. tabula, K1) un kopīgā lomas pārbaude admin lapām."""
from functools import wraps

from flask import Blueprint, abort, g, redirect, render_template, request, url_for
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.db import Sesija
from app.Modeli import Pasutijums, Prece
from app.Modeli.Lietotajs import LOMA_ADMINISTRATORS
from app.Modeli.Pasutijums import STATUSI, STATUSU_TEKSTI


def adminLapa(funkcija):
    """HTML logiem: nepieslēgtu lietotāju pāradresē uz L05, citu lomu - 403 (K1)."""
    @wraps(funkcija)
    def iesainojums(*args, **kwargs):
        lietotajs = g.get("lietotajs")
        if lietotajs is None:
            return redirect(url_for("lietotaji_lapas.lapaPieslegties", atpakal=request.full_path))
        if lietotajs.loma != LOMA_ADMINISTRATORS:
            abort(403)
        if lietotajs.jamaina_parole:
            return redirect("/konts#parole")
        return funkcija(*args, **kwargs)
    return iesainojums


class AdminKontrolieris:
    @staticmethod
    @adminLapa
    def lapaKopsavilkums():
        """L20: pasūtījumu skaits pa statusiem, manuālā apstrāde, preču atlikumi, jaunākie pasūtījumi."""
        with Sesija() as s:
            pa_statusiem = dict(s.execute(select(Pasutijums.statuss, func.count()).group_by(Pasutijums.statuss)).all())
            manuali = s.scalar(select(func.count()).select_from(Pasutijums).where(Pasutijums.manuala_apstrade.is_(True)))
            precu_skaits = s.scalar(select(func.count()).select_from(Prece).where(Prece.pieejams == "Jā"))
            beigusies = s.scalar(
                select(func.count()).select_from(Prece)
                .where(Prece.pieejams == "Jā", Prece.atlikums - Prece.rezervets <= 0)
            )
            jaunakie = s.scalars(
                select(Pasutijums).options(selectinload(Pasutijums.lietotajs))
                .order_by(Pasutijums.izveidots.desc(), Pasutijums.id.desc()).limit(10)
            ).all()
            pasutijumi = [
                {"numurs": p.numurs, "izveidots": p.izveidots, "statuss": p.statuss,
                 "statuss_teksts": STATUSU_TEKSTI[p.statuss], "kopsumma": p.kopsumma,
                 "pircejs": p.lietotajs.epasts if p.lietotajs else "(dzēsts konts)",
                 "manuala_apstrade": p.manuala_apstrade}
                for p in jaunakie
            ]
        return render_template(
            "admin/kopsavilkums.html",
            pa_statusiem={st: pa_statusiem.get(st, 0) for st in STATUSI if st != "Jauns"},
            statusu_teksti=STATUSU_TEKSTI, manuali=manuali, precu_skaits=precu_skaits,
            beigusies=beigusies, pasutijumi=pasutijumi,
        )


lapas = Blueprint("admin_lapas", __name__, url_prefix="/admin")
lapas.add_url_rule("", view_func=AdminKontrolieris.lapaKopsavilkums, methods=["GET"])
