"""Lietotnes iestatījumi (PPA 2.3.3.).

Visas vērtības tiek nolasītas no vides mainīgajiem (.env failu nolasa
Docker Compose). Slepenās vērtības kodā un repozitorijā netiek glabātas.
"""
import os
from datetime import timedelta


def _bool(nosaukums: str, noklusejums: bool) -> bool:
    vertiba = os.environ.get(nosaukums)
    if vertiba is None:
        return noklusejums
    return vertiba.strip().lower() in ("1", "true", "ja", "yes")


def _obligats(nosaukums: str) -> str:
    vertiba = os.environ.get(nosaukums)
    if not vertiba:
        raise RuntimeError(f"Nav iestatīts obligātais vides mainīgais {nosaukums}")
    return vertiba


class Config:
    # --- Datu bāze (MySQL 8.0, PyMySQL draiveris) ---
    DB_HOST = os.environ.get("DB_HOST", "db")
    DB_PORT = int(os.environ.get("DB_PORT", "3306"))
    DB_NOSAUKUMS = os.environ.get("DB_NOSAUKUMS", "lietotne")
    DB_LIETOTAJS = os.environ.get("DB_LIETOTAJS", "lietotne")
    DB_PAROLE = os.environ.get("DB_PAROLE", "")

    @classmethod
    def db_url(cls) -> str:
        from sqlalchemy.engine import URL

        return URL.create(
            "mysql+pymysql",
            username=cls.DB_LIETOTAJS,
            password=cls.DB_PAROLE,
            host=cls.DB_HOST,
            port=cls.DB_PORT,
            database=cls.DB_NOSAUKUMS,
            query={"charset": "utf8mb4"},
        ).render_as_string(hide_password=False)

    # --- Sesija (K1, PPA 2.1.10.) ---
    SECRET_KEY = os.environ.get("SESIJAS_ATSLEGA", "")
    SESSION_COOKIE_NAME = "lietotne_sesija"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = _bool("SESIJA_SECURE", True)
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30)
    SESSION_REFRESH_EACH_REQUEST = True

    # --- Klienta IP aiz starpnieka (PPA 2.3.6.) ---
    UZTICAMIE_STARPNIEKI = [
        ip.strip()
        for ip in os.environ.get("UZTICAMIE_STARPNIEKI", "").split(",")
        if ip.strip()
    ]

    # --- E-pasts (K2) ---
    SMTP_HOST = os.environ.get("SMTP_HOST", "epasts")
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "1025"))
    SMTP_TLS = _bool("SMTP_TLS", False)
    SMTP_LIETOTAJS = os.environ.get("SMTP_LIETOTAJS", "")
    SMTP_PAROLE = os.environ.get("SMTP_PAROLE", "")
    SUTITAJA_ADRESE = os.environ.get("SUTITAJA_ADRESE", "veikals@lietotne.local")

    # --- Ārējās sistēmas (M5, M6; PPA 4.4.) ---
    HMAC_ATSLEGA = os.environ.get("HMAC_ATSLEGA", "")
    APMAKSAS_API_ADRESE = os.environ.get("APMAKSAS_API_ADRESE", "http://imitacija:8001")
    # Adrese, ko atver pircēja pārlūks (atgriešanās no apmaksas, saites e-pastos)
    VEIKALA_PUBLISKA_ADRESE = os.environ.get("VEIKALA_PUBLISKA_ADRESE", "http://localhost:8000").rstrip("/")
    # Adrese, uz kuru ārējās sistēmas sūta paziņojumus (Docker iekšējā tīklā - http://lietotne:8000)
    VEIKALA_PAZINOJUMU_ADRESE = os.environ.get("VEIKALA_PAZINOJUMU_ADRESE", "http://lietotne:8000").rstrip("/")
    AREJAS_SISTEMAS_TAIMAUTS = 10  # sekundes (PPS 4.3.)

    # --- K4 plānotājs ---
    PLANOTAJA_INTERVALS = int(os.environ.get("PLANOTAJA_INTERVALS", "300"))  # sekundes (PPA 2.1.13.)

    # --- Faili ---
    STORAGE_DIREKTORIJA = os.environ.get("STORAGE_DIREKTORIJA", "/srv/lietotne/storage")
    MAX_CONTENT_LENGTH = 3 * 1024 * 1024  # pieprasījuma ķermenis; attēlam pašam - 2 MB (P7.1)

    @classmethod
    def parbaudit(cls) -> None:
        """Palaišanas brīdī pārbauda, vai slepenās vērtības ir iestatītas."""
        _obligats("DB_PAROLE")
        _obligats("SESIJAS_ATSLEGA")
        _obligats("HMAC_ATSLEGA")
