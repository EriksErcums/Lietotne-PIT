"""K2 "E-pasta serviss" (PPA 2.1.11., 42. tabula).

Šabloni atrodas /skati/epasts/<sablons>.txt. Pirmā rinda "Temats: ...",
pārējais ir teksts ar $mainigajiem (string.Template).
Nosūtīšanas kļūda tiek ierakstīta žurnālā, bet nepārtrauc pamatdarbību.
"""
import logging
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path
from string import Template

from config.config import Config

SABLONU_DIREKTORIJA = Path(__file__).resolve().parents[2] / "skati" / "epasts"
log = logging.getLogger("lietotne.epasts")


class EpastaServiss:
    @staticmethod
    def _sagatavot(sablons: str, dati: dict) -> tuple[str, str]:
        saturs = (SABLONU_DIREKTORIJA / f"{sablons}.txt").read_text(encoding="utf-8")
        pirma, _, teksts = saturs.partition("\n")
        temats = pirma.removeprefix("Temats:").strip()
        return Template(temats).safe_substitute(dati), Template(teksts.lstrip()).safe_substitute(dati)

    @staticmethod
    def sutit(adresats: str, sablons: str, dati: dict) -> bool:
        try:
            temats, teksts = EpastaServiss._sagatavot(sablons, dati)
            zina = EmailMessage()
            zina["From"] = Config.SUTITAJA_ADRESE
            zina["To"] = adresats
            zina["Subject"] = temats
            zina.set_content(teksts)

            with smtplib.SMTP(Config.SMTP_HOST, Config.SMTP_PORT, timeout=10) as smtp:
                if Config.SMTP_TLS:
                    smtp.starttls(context=ssl.create_default_context())
                if Config.SMTP_LIETOTAJS:
                    smtp.login(Config.SMTP_LIETOTAJS, Config.SMTP_PAROLE)
                smtp.send_message(zina)
            return True
        except Exception as kluda:
            log.warning("E-pasts '%s' netika nosūtīts: %s", sablons, kluda)
            from app.Servisi.Zurnals import Zurnals

            Zurnals.ierakstit(
                "sistema", "epasts", None, "epasts_kluda", f"{sablons}: {type(kluda).__name__}"
            )
            return False
