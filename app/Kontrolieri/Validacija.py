"""Kopīgās ievaddatu pārbaudes kontrolieriem (PPA 19. tabula)."""
import re

from email_validator import EmailNotValidError, validate_email
from flask import jsonify, request

TALRUNIS_RE = re.compile(r"^\+371\d{8}$")
INDEKSS_RE = re.compile(r"^LV-\d{4}$")
PAROLE_BURTS_RE = re.compile(r"[^\W\d_]")  # jebkurš burts, arī ā, č, ...
PAROLE_CIPARS_RE = re.compile(r"\d")

OBLIGATS = "Šim laukam jābūt aizpildītam."


def ievaddati() -> dict:
    """JSON pieprasījuma ķermenis vai formas dati (HTML skatiem nākotnē)."""
    if request.is_json:
        dati = request.get_json(silent=True)
        return dati if isinstance(dati, dict) else {}
    return request.form.to_dict()


def teksts(dati: dict, lauks: str) -> str:
    vertiba = dati.get(lauks)
    return vertiba.strip() if isinstance(vertiba, str) else ""


def kludas_atbilde(kludas: dict, statuss: int = 422):
    return jsonify(kluda="Ievadītie dati nav korekti.", kludas=kludas), statuss


def parbauditEpastu(epasts: str) -> tuple[str | None, str | None]:
    """Atgriež (normalizēts e-pasts, kļūda)."""
    if not epasts:
        return None, OBLIGATS
    if len(epasts) > 100:
        return None, "E-pasts nedrīkst pārsniegt 100 simbolus."
    try:
        rez = validate_email(epasts, check_deliverability=False)
    except EmailNotValidError:
        return None, "Nekorekts e-pasta formāts."
    return rez.normalized, None


def parbauditParoli(parole: str, parole2: str) -> str | None:
    if not parole:
        return OBLIGATS
    if len(parole) < 8 or not PAROLE_BURTS_RE.search(parole) or not PAROLE_CIPARS_RE.search(parole):
        return "Parolei jābūt vismaz 8 simbolus garai un jāsatur vismaz viens burts un viens cipars."
    if len(parole.encode("utf-8")) > 72:
        return "Parole ir pārāk gara (maksimums 72 baiti)."
    if parole != parole2:
        return "Paroles nesakrīt."
    return None


def parbauditPircejaDatus(dati: dict, kludas: dict) -> dict:
    """Pārbauda vārdu, uzvārdu, tālruni un adresi (P1.1, P1.3). Atgriež tīros datus."""
    tiri = {}
    for lauks, garums, nosaukums in (("vards", 30, "Vārds"), ("uzvards", 30, "Uzvārds")):
        v = teksts(dati, lauks)
        if not v:
            kludas[lauks] = OBLIGATS
        elif len(v) > garums:
            kludas[lauks] = f"{nosaukums} nedrīkst pārsniegt {garums} simbolus."
        tiri[lauks] = v

    talrunis = teksts(dati, "talrunis").replace(" ", "")
    if not talrunis:
        kludas["talrunis"] = OBLIGATS
    elif not TALRUNIS_RE.match(talrunis):
        kludas["talrunis"] = "Tālrunim jābūt formātā +371xxxxxxxx."
    tiri["talrunis"] = talrunis

    for lauks, garums in (("adrese_iela", 100), ("adrese_pilseta", 50)):
        v = teksts(dati, lauks)
        if len(v) > garums:
            kludas[lauks] = f"Vērtība nedrīkst pārsniegt {garums} simbolus."
        tiri[lauks] = v or None

    indekss = teksts(dati, "adrese_indekss").upper()
    if indekss and not INDEKSS_RE.match(indekss):
        kludas["adrese_indekss"] = "Pasta indeksam jābūt formātā LV-1234."
    tiri["adrese_indekss"] = indekss or None
    return tiri
