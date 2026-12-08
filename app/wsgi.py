"""WSGI ieejas punkts (PPA 2. nod., 4. tabula).

Katram pieprasījumam secīgi:
  1) vispārīgā pieprasījumu limita pārbaude (K1 Limitators),
  2) lietotāja sesijas pārbaude (K1 Auth),
  3) CSRF pārbaude visiem ne-GET pieprasījumiem (K1 Csrf).
Ārējo sistēmu galapunktiem (P5.2, P6.2) 1) un 3) netiek piemēroti -
tos aizsargā HMAC paraksts un atsevišķs nederīga paraksta limits.

Palaišana: gunicorn "app.wsgi:aplikacija"
"""
import logging
from decimal import Decimal, InvalidOperation
from pathlib import Path

from flask import Flask, g, jsonify, render_template, request, session
from sqlalchemy import func, select, text
from werkzeug.exceptions import HTTPException
from whitenoise import WhiteNoise

from app.db import Sesija, engine
from app.Modeli import GrozaIeraksts
from app.Kontrolieri import (
    AdminKontrolieris, AdminPrecesKontrolieris, ApmaksaKontrolieris, GrozsKontrolieris,
    KatalogsKontrolieris, LietotajsKontrolieris, PasutijumsKontrolieris, PiegadeKontrolieris,
)
from app.Servisi.Auth import Auth
from app.Servisi.Csrf import Csrf
from app.Servisi.Limitators import Limitators
from config.config import Config

SAKNE = Path(__file__).resolve().parents[1]

# Ceļi bez vispārīgā limita un CSRF (ārējās sistēmas, veselības pārbaude)
AREJIE_GALAPUNKTI = ("/api/apmaksa/rezultats", "/api/piegade/statuss")
BEZ_LIMITA = AREJIE_GALAPUNKTI + ("/api/veseliba",)

# Content-Security-Policy HTML lapām: tikai pašas vietnes skripti un stili,
# nekādu iekļautu (inline) skriptu - papildu aizsardzība pret XSS (PPS 3.2.2.)
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "form-action 'self'; frame-ancestors 'none'; base-uri 'self'"
)


def eur(summa) -> str:
    """Summa ar divām zīmēm aiz komata un valūtu: 1 234,50 EUR (PPS 3.2.5.)."""
    try:
        d = Decimal(str(summa)).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError):
        return str(summa)
    vesela, _, dalas = f"{d:,.2f}".partition(".")
    return f"{vesela.replace(',', ' ')},{dalas} EUR"


def datums(vertiba) -> str:
    """Datums formātā dd.mm.gggg (PPS 3.2.5.)."""
    return vertiba.strftime("%d.%m.%Y") if vertiba else ""


def likme(vertiba) -> str:
    """PVN likme bez liekām nullēm: 21.00 -> 21, 5.50 -> 5,5."""
    try:
        d = Decimal(str(vertiba)).normalize()
    except (InvalidOperation, ValueError):
        return str(vertiba)
    return f"{d:f}".replace(".", ",")


def tonis(kods: str) -> int:
    """Stabils krāsas tonis (0-5) preces attēla aizvietotājam."""
    return sum(map(ord, str(kods))) % 6


def sakumburti(nosaukums: str) -> str:
    vardi = [v for v in str(nosaukums).split() if v[:1].isalpha()]
    return "".join(v[0] for v in vardi[:2]).upper() or "?"


def _ir_api() -> bool:
    return request.path.startswith("/api/")


def izveidot_lietotni(parbaudit_konfiguraciju: bool = True) -> Flask:
    if parbaudit_konfiguraciju:
        Config.parbaudit()

    lietotne = Flask(__name__, static_folder=None, template_folder=str(SAKNE / "skati"))
    lietotne.config.from_object(Config)
    lietotne.json.ensure_ascii = False  # latviešu burti JSON atbildēs bez \u kodiem
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    # ----------------------------------------------------------- kontrolieri
    lietotne.register_blueprint(LietotajsKontrolieris.bp)
    lietotne.register_blueprint(KatalogsKontrolieris.bp)
    lietotne.register_blueprint(GrozsKontrolieris.bp)
    lietotne.register_blueprint(PasutijumsKontrolieris.bp)
    lietotne.register_blueprint(ApmaksaKontrolieris.bp)
    lietotne.register_blueprint(PiegadeKontrolieris.bp)
    lietotne.register_blueprint(AdminPrecesKontrolieris.bp)
    # HTML logi (skati /skati/*.html)
    lietotne.register_blueprint(KatalogsKontrolieris.lapas)
    lietotne.register_blueprint(GrozsKontrolieris.lapas)
    lietotne.register_blueprint(LietotajsKontrolieris.lapas)
    lietotne.register_blueprint(PasutijumsKontrolieris.lapas)
    lietotne.register_blueprint(ApmaksaKontrolieris.lapas)
    lietotne.register_blueprint(AdminKontrolieris.lapas)
    lietotne.register_blueprint(AdminPrecesKontrolieris.lapas)

    lietotne.add_template_filter(eur, "eur")
    lietotne.add_template_filter(datums, "datums")
    lietotne.add_template_filter(likme, "likme")
    lietotne.add_template_filter(tonis, "tonis")
    lietotne.add_template_filter(sakumburti, "sakumburti")

    @lietotne.context_processor
    def _kopigie_dati():
        """Dati kopīgajai galvenei (PPA 4.1.): lietotājs, groza preču skaits, CSRF, kategorijas.

        Ja DB nav pieejama (piem., kļūdas lapai), galvene tiek attēlota bez šiem datiem.
        """
        lietotajs = g.get("lietotajs")
        dati = {"lietotajs": lietotajs, "groza_skaits": 0, "izvelne": [], "csrf_zetons": Csrf.zetons()}
        try:
            sesijas_id = session.get("sesijas_id")
            if lietotajs is not None or sesijas_id:
                filtrs = GrozaIeraksts.filtrs(lietotajs.id if lietotajs else None, sesijas_id)
                with Sesija() as s:
                    dati["groza_skaits"] = int(
                        s.scalar(select(func.coalesce(func.sum(GrozaIeraksts.daudzums), 0)).where(filtrs))
                    )
            dati["izvelne"] = KatalogsKontrolieris.kategorijuKoks()
        except Exception:
            lietotne.logger.warning("Galvenes datus neizdevās ielādēt", exc_info=True)
        return dati

    # ----------------------------------------------------------- pirms pieprasījuma
    @lietotne.before_request
    def _parbaudes():
        g.klienta_ip = Limitators.klientaIp(request)

        if request.path not in BEZ_LIMITA:
            atlauts, sekundes = Limitators.parbaudit("visparejais", g.klienta_ip)
            if not atlauts:
                if _ir_api():
                    return Limitators.atbilde429(sekundes)
                atbilde = Limitators.atbilde429(sekundes)
                html = render_template("kluda.html", kods=429, zina=atbilde.get_json()["kluda"])

                return html, 429, {"Retry-After": str(sekundes)}

        Auth.ieladetLietotaju()

        if request.path not in AREJIE_GALAPUNKTI and not Csrf.parbauditPieprasijumu():
            return jsonify(kluda="Nederīgs vai trūkstošs CSRF žetons. Atjaunojiet lapu."), 403
        return None

    @lietotne.after_request
    def _drosibas_galvenes(atbilde):
        atbilde.headers.setdefault("X-Content-Type-Options", "nosniff")
        atbilde.headers.setdefault("X-Frame-Options", "DENY")
        atbilde.headers.setdefault("Referrer-Policy", "same-origin")
        if _ir_api():
            atbilde.headers.setdefault("Cache-Control", "no-store")
        elif atbilde.mimetype == "text/html":
            atbilde.headers.setdefault("Content-Security-Policy", CSP)
            atbilde.headers.setdefault("Cache-Control", "no-store")
        return atbilde

    # ----------------------------------------------------------- palīgmaršruti
    @lietotne.get("/api/csrf")
    def csrf_zetons():
        return jsonify(csrf_zetons=Csrf.zetons())

    @lietotne.get("/api/veseliba")
    def veseliba():
        try:
            with engine.connect() as s:
                s.execute(text("SELECT 1"))
            return jsonify(statuss="ok", db="ok")
        except Exception:
            return jsonify(statuss="kluda", db="nav pieejama"), 503

    # ----------------------------------------------------------- kļūdas: API - JSON, lapām - HTML
    LAPU_ZINAS = {
        403: "Jums nav piekļuves šai lapai.",
        404: "Lapa nav atrasta.",
        405: "Šī darbība nav atļauta.",
        413: "Augšupielādētais fails ir pārāk liels.",
    }

    @lietotne.errorhandler(HTTPException)
    def _http_kluda(kluda: HTTPException):
        if _ir_api():
            if kluda.code == 413:
                return jsonify(kluda="Fails ir pārāk liels (maksimums 2 MB)."), 413
            return jsonify(kluda=kluda.description), kluda.code
        zina = kluda.description if kluda.code == 404 and "Prece" in (kluda.description or "") \
            else LAPU_ZINAS.get(kluda.code, "Pieprasījumu neizdevās apstrādāt.")
        return render_template("kluda.html", kods=kluda.code, zina=zina), kluda.code

    @lietotne.errorhandler(Exception)
    def _iekseja_kluda(kluda: Exception):
        lietotne.logger.exception("Neapstrādāta kļūda")
        zina = "Radās iekšēja kļūda. Lūdzu, mēģiniet vēlāk."
        if _ir_api():
            return jsonify(kluda=zina), 500
        return render_template("kluda.html", kods=500, zina=zina), 500

    return lietotne


# Gunicorn ielādē šo objektu; WhiteNoise apkalpo /public kā /static/
aplikacija = WhiteNoise(izveidot_lietotni(), root=str(SAKNE / "public"), prefix="static/")
