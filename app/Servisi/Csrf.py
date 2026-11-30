"""K1 CSRF aizsardzība (PPA 2.1.10.).

Žetons glabājas sesijā. Klients to iegūst ar GET /api/csrf un sūta
galvenē X-CSRF-Token (JSON API) vai formas laukā csrf_zetons (HTML skati).
"""
import hmac
import secrets

from flask import request, session

DROSAS_METODES = {"GET", "HEAD", "OPTIONS"}


class Csrf:
    @staticmethod
    def zetons() -> str:
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return session["csrf"]

    @staticmethod
    def parbaudit(zetons: str | None) -> bool:
        sagaidamais = session.get("csrf")
        if not sagaidamais or not zetons:
            return False
        return hmac.compare_digest(sagaidamais, zetons)

    @staticmethod
    def parbauditPieprasijumu() -> bool:
        if request.method in DROSAS_METODES:
            return True
        zetons = request.headers.get("X-CSRF-Token") or request.form.get("csrf_zetons")
        return Csrf.parbaudit(zetons)
