"""K1 "Autentifikācija un tiesības" (PPA 2.1.10.).

Sesija tiek glabāta parakstītā sīkdatnē (HttpOnly, Secure, SameSite=Lax);
tajā ir tikai lietotāja id, loma, groza sesijas_id un CSRF žetons.
Konta statuss tiek pārbaudīts DB katrā pieprasījumā.
"""
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps

import bcrypt
from flask import g, jsonify, session

from app.db import Sesija
from app.Modeli import Lietotajs

NEAKTIVITATES_LAIKS = timedelta(minutes=30)

# Fiktīvs jaucējkods - lai atbildes laiks neatklātu, vai e-pasts eksistē
_FIKTIVS_HASH = bcrypt.hashpw(b"fiktiva-parole-123", bcrypt.gensalt())


def _tagad() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Auth:
    # ------------------------------------------------------------ paroles
    @staticmethod
    def jaucejkods(parole: str) -> str:
        return bcrypt.hashpw(parole.encode("utf-8"), bcrypt.gensalt()).decode("ascii")

    @staticmethod
    def parbauditParoli(parole: str, paroles_hash: str | None) -> bool:
        if not paroles_hash:
            bcrypt.checkpw(parole.encode("utf-8"), _FIKTIVS_HASH)
            return False
        return bcrypt.checkpw(parole.encode("utf-8"), paroles_hash.encode("ascii"))

    # ------------------------------------------------------------ sesija
    @staticmethod
    def sesijasId() -> str:
        """Groza identifikators nereģistrētam lietotājam (secrets.token_hex(32))."""
        if "sesijas_id" not in session:
            session["sesijas_id"] = secrets.token_hex(32)
        return session["sesijas_id"]

    @staticmethod
    def pieslegt(lietotajs: Lietotajs) -> None:
        """Izveido jaunu sesiju: iepriekšējo identifikatoru anulē (sesijas fiksācijas aizsardzība)."""
        session.clear()
        session.permanent = True
        session["lietotaja_id"] = lietotajs.id
        session["loma"] = lietotajs.loma
        session["sesijas_id"] = secrets.token_hex(32)
        session["pedeja_aktivitate"] = _tagad().isoformat()

    @staticmethod
    def atslegt() -> None:
        session.clear()

    @staticmethod
    def ieladetLietotaju() -> None:
        """Izsauc before_request: ielādē lietotāju g.lietotajs, pārbauda neaktivitāti un statusu."""
        g.lietotajs = None
        lietotaja_id = session.get("lietotaja_id")
        if lietotaja_id is None:
            return

        pedeja = session.get("pedeja_aktivitate")
        if pedeja and _tagad() - datetime.fromisoformat(pedeja) > NEAKTIVITATES_LAIKS:
            session.clear()
            return

        with Sesija() as s:
            lietotajs = s.get(Lietotajs, lietotaja_id)
        if lietotajs is None or lietotajs.statuss != "aktivs" or lietotajs.loma != session.get("loma"):
            session.clear()
            return

        session["pedeja_aktivitate"] = _tagad().isoformat()
        g.lietotajs = lietotajs

    # ------------------------------------------------------------ tiesības
    @staticmethod
    def pieprasitLomu(*lomas: str):
        """Dekorators kontroliera metodēm: 401, ja nav pieslēdzies; 403, ja nav atļautās lomas."""

        def dekorators(funkcija):
            @wraps(funkcija)
            def iesainojums(*args, **kwargs):
                lietotajs = g.get("lietotajs")
                if lietotajs is None:
                    return jsonify(kluda="Nepieciešams pieslēgties."), 401
                if lomas and lietotajs.loma not in lomas:
                    return jsonify(kluda="Jums nav tiesību veikt šo darbību."), 403
                if lietotajs.jamaina_parole and funkcija.__name__ != "mainitParoli":
                    return jsonify(kluda="Vispirms nomainiet pagaidu paroli."), 403
                return funkcija(*args, **kwargs)

            return iesainojums

        return dekorators
