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
from pathlib import Path

from flask import Flask, g, jsonify, request
from sqlalchemy import text
from werkzeug.exceptions import HTTPException
from whitenoise import WhiteNoise

from app.db import engine
from app.Kontrolieri import GrozsKontrolieris, KatalogsKontrolieris, LietotajsKontrolieris
from app.Servisi.Auth import Auth
from app.Servisi.Csrf import Csrf
from app.Servisi.Limitators import Limitators
from config.config import Config

SAKNE = Path(__file__).resolve().parents[1]

# Ceļi bez vispārīgā limita un CSRF (ārējās sistēmas, veselības pārbaude)
AREJIE_GALAPUNKTI = ("/api/apmaksa/rezultats", "/api/piegade/statuss")
BEZ_LIMITA = AREJIE_GALAPUNKTI + ("/api/veseliba",)


def izveidot_lietotni(parbaudit_konfiguraciju: bool = True) -> Flask:
    if parbaudit_konfiguraciju:
        Config.parbaudit()

    lietotne = Flask(__name__, static_folder=None)
    lietotne.config.from_object(Config)
    lietotne.json.ensure_ascii = False  # latviešu burti JSON atbildēs bez \u kodiem
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    # ----------------------------------------------------------- kontrolieri
    lietotne.register_blueprint(LietotajsKontrolieris.bp)
    lietotne.register_blueprint(KatalogsKontrolieris.bp)
    lietotne.register_blueprint(GrozsKontrolieris.bp)

    # ----------------------------------------------------------- pirms pieprasījuma
    @lietotne.before_request
    def _parbaudes():
        g.klienta_ip = Limitators.klientaIp(request)

        if request.path not in BEZ_LIMITA:
            atlauts, sekundes = Limitators.parbaudit("visparejais", g.klienta_ip)
            if not atlauts:
                return Limitators.atbilde429(sekundes)

        Auth.ieladetLietotaju()

        if request.path not in AREJIE_GALAPUNKTI and not Csrf.parbauditPieprasijumu():
            return jsonify(kluda="Nederīgs vai trūkstošs CSRF žetons. Atjaunojiet lapu."), 403
        return None

    @lietotne.after_request
    def _drosibas_galvenes(atbilde):
        atbilde.headers.setdefault("X-Content-Type-Options", "nosniff")
        atbilde.headers.setdefault("X-Frame-Options", "DENY")
        atbilde.headers.setdefault("Referrer-Policy", "same-origin")
        if request.path.startswith("/api/"):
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

    # ----------------------------------------------------------- kļūdas JSON formātā
    @lietotne.errorhandler(HTTPException)
    def _http_kluda(kluda: HTTPException):
        return jsonify(kluda=kluda.description), kluda.code

    @lietotne.errorhandler(Exception)
    def _iekseja_kluda(kluda: Exception):
        lietotne.logger.exception("Neapstrādāta kļūda")
        return jsonify(kluda="Radās iekšēja kļūda. Lūdzu, mēģiniet vēlāk."), 500

    return lietotne


# Gunicorn ielādē šo objektu; WhiteNoise apkalpo /public kā /static/
aplikacija = WhiteNoise(izveidot_lietotni(), root=str(SAKNE / "public"), prefix="static/")
