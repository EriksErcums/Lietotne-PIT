"""K1 "Pieprasījumu limitēšana" (PPA 2.1.10., 33. tabula; PPS 3.2.2.).

Fiksēta laika loga skaitītāji tabulā pieprasijumu_limiti. Skaitītājs tiek
atjaunināts ar vienu atomisku INSERT ... ON DUPLICATE KEY UPDATE, lai
paralēlie Gunicorn procesi nevarētu apiet limitu.
"""
import hashlib
import ipaddress
import math
from datetime import datetime, timedelta, timezone

from flask import Request, current_app, jsonify
from sqlalchemy import case, select
from sqlalchemy.dialects.mysql import insert as mysql_insert

from app.db import engine
from app.Modeli import Konfiguracija, PieprasijumuLimits

TABULA = PieprasijumuLimits.__table__

# Noklusētās vērtības, ja konfiguracija tabulā parametra nav (PPA 2.1.10.)
NOKLUSETIE_LIMITI = {
    "pieslegsanas": "10/60",
    "registracija": "5/3600",
    "atjaunosana_ip": "3/3600",
    "atjaunosana_epasts": "3/3600",
    "visparejais": "120/60",
    "nederigs_paraksts": "20/60",
}


def _tagad() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


class Limitators:
    @staticmethod
    def nolasitLimitu(darbiba: str) -> tuple[int, int]:
        """Atgriež (skaits, sekundes) no konfigurācijas formātā "skaits/sekundes"."""
        vertiba = Konfiguracija.iegut(f"limits_{darbiba}", NOKLUSETIE_LIMITI.get(darbiba, "0/60"))
        try:
            skaits, sekundes = (int(x) for x in vertiba.split("/", 1))
        except (AttributeError, ValueError):
            skaits, sekundes = (int(x) for x in NOKLUSETIE_LIMITI.get(darbiba, "0/60").split("/"))
        return max(0, skaits), max(1, sekundes)

    @staticmethod
    def epastaAtslega(epasts: str) -> str:
        """Limita atslēgā e-pasta vietā glabā normalizētas adreses SHA-256 jaucējkodu."""
        return hashlib.sha256(epasts.strip().lower().encode("utf-8")).hexdigest()

    @staticmethod
    def parbaudit(darbiba: str, atslega: str) -> tuple[bool, int]:
        """Palielina skaitītāju un atgriež (atļauts, atlikušās sekundes līdz loga beigām)."""
        skaits, sekundes = Limitators.nolasitLimitu(darbiba)
        if skaits == 0:  # 0 atspējo limitu
            return True, 0

        tagad = _tagad()
        robeza = tagad - timedelta(seconds=sekundes)
        pilna_atslega = f"{darbiba}:{atslega}"[:100]

        vecs_logs = TABULA.c.loga_sakums <= robeza
        ievade = mysql_insert(TABULA).values(atslega=pilna_atslega, loga_sakums=tagad, skaititajs=1)
        # Secība ir svarīga: MySQL piešķīrumus izpilda no kreisās uz labo,
        # tāpēc skaititajs jāaprēķina, pirms tiek mainīts loga_sakums.
        ievade = ievade.on_duplicate_key_update(
            [
                ("skaititajs", case((vecs_logs, 1), else_=TABULA.c.skaititajs + 1)),
                ("loga_sakums", case((vecs_logs, tagad), else_=TABULA.c.loga_sakums)),
            ]
        )

        with engine.begin() as savienojums:
            savienojums.execute(ievade)
            rinda = savienojums.execute(
                select(TABULA.c.skaititajs, TABULA.c.loga_sakums).where(
                    TABULA.c.atslega == pilna_atslega
                )
            ).one()

        if rinda.skaititajs <= skaits:
            return True, 0

        atlikusas = (rinda.loga_sakums + timedelta(seconds=sekundes) - tagad).total_seconds()
        atlikusas = max(1, int(math.ceil(atlikusas)))

        if rinda.skaititajs == skaits + 1:  # pirmais pārsniegums šajā logā
            from app.Servisi.Zurnals import Zurnals

            Zurnals.ierakstit(
                "sistema", "limits", None, "limits_parsniegts", f"darbiba={darbiba}"
            )
        return False, atlikusas

    @staticmethod
    def atbilde429(atlikusas_sekundes: int):
        """HTTP 429 ar Retry-After un latvisku paziņojumu (PPS 3.2.2.)."""
        minutes = max(1, math.ceil(atlikusas_sekundes / 60))
        atbilde = jsonify(
            kluda=f"Pārāk daudz pieprasījumu. Lūdzu, mēģiniet vēlreiz pēc {minutes} min."
        )
        atbilde.status_code = 429
        atbilde.headers["Retry-After"] = str(atlikusas_sekundes)
        return atbilde

    @staticmethod
    def klientaIp(pieprasijums: Request) -> str:
        """Klienta IP: no savienojuma; tikai uzticama starpnieka gadījumā -
        pēdējais X-Forwarded-For ieraksts (PPA 2.3.6.)."""
        ip = pieprasijums.remote_addr or "0.0.0.0"
        uzticamie = current_app.config.get("UZTICAMIE_STARPNIEKI", [])
        if ip in uzticamie:
            xff = pieprasijums.headers.get("X-Forwarded-For", "")
            pedejais = xff.split(",")[-1].strip() if xff else ""
            try:
                ipaddress.ip_address(pedejais)
                ip = pedejais
            except ValueError:
                pass
        return ip
