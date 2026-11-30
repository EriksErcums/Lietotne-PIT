"""Ārējo sistēmu imitācija (PPA 2.3.2., 4.4.).

Realizē to pašu API, ko apmaksas sistēma un piegādātājs:
  POST /payments   - apmaksas pieprasījums -> payment_url, payment_id
  GET  /maksat/<id> - testētāja lapa: izvēlas rezultātu (veiksmīgs / neveiksmīgs / atcelts)
  POST /refunds    - atmaksa
  POST /shipments  - piegādes pieprasījums -> tracking_number
  GET  /sutijumi   - testētāja lapa: atzīmēt sūtījumu kā piegādātu / neizdevušos

Paziņojumi uz Lietotni tiek parakstīti ar HMAC-SHA256 (tā pati atslēga kā Lietotnē).
Dati glabājas tikai atmiņā - konteinera restartējot tie pazūd.
"""
import hashlib
import hmac
import html
import json
import os
import secrets
from datetime import datetime, timezone

import requests
from flask import Flask, abort, jsonify, redirect, request

HMAC_ATSLEGA = os.environ.get("HMAC_ATSLEGA", "").encode("utf-8")
PUBLISKA_ADRESE = os.environ.get("IMITACIJA_PUBLISKA_ADRESE", "http://localhost:8001")
LIETOTNES_ADRESE = os.environ.get("LIETOTNES_IEKSEJA_ADRESE", "http://lietotne:8000")

app = Flask(__name__)
maksajumi: dict[str, dict] = {}
sutijumi: dict[str, dict] = {}


# ------------------------------------------------------------------ paraksts
def parakstit(dati: dict) -> str:
    """HMAC-SHA256 no visiem laukiem, izņemot 'signature' (kanoniskais JSON)."""
    kanonisks = json.dumps(
        {k: v for k, v in dati.items() if k != "signature"},
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    return hmac.new(HMAC_ATSLEGA, kanonisks.encode("utf-8"), hashlib.sha256).hexdigest()


def parbaudit_parakstu(dati: dict) -> bool:
    return hmac.compare_digest(str(dati.get("signature", "")), parakstit(dati))


def nosutit_pazinojumu(url: str, dati: dict) -> int:
    dati = {**dati, "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    dati["signature"] = parakstit(dati)
    try:
        return requests.post(url, json=dati, timeout=10).status_code
    except requests.RequestException:
        return 0


def ienakosie() -> dict:
    dati = request.get_json(silent=True)
    if not isinstance(dati, dict) or not parbaudit_parakstu(dati):
        abort(400, "Nederīgs paraksts")
    return dati


# ------------------------------------------------------------------ apmaksa
@app.post("/payments")
def payments():
    dati = ienakosie()
    payment_id = "PAY-" + secrets.token_hex(8)
    maksajumi[payment_id] = dati
    return jsonify(payment_id=payment_id, payment_url=f"{PUBLISKA_ADRESE}/maksat/{payment_id}")


@app.route("/maksat/<payment_id>", methods=["GET", "POST"])
def maksat(payment_id: str):
    m = maksajumi.get(payment_id) or abort(404)
    if request.method == "POST":
        statuss = request.form.get("statuss")
        if statuss not in ("success", "failed", "cancelled"):
            abort(400)
        nosutit_pazinojumu(m["notify_url"], {
            "order_id": m["order_id"], "payment_id": payment_id,
            "status": statuss, "amount": m["amount"],
        })
        return redirect(m["return_url"])
    return f"""<!doctype html><meta charset="utf-8"><title>Apmaksas imitācija</title>
<h1>Apmaksas imitācija</h1>
<p>Pasūtījums <b>{html.escape(str(m['order_id']))}</b>, summa <b>{html.escape(str(m['amount']))} EUR</b>,
veids {html.escape(str(m.get('method')))}</p>
<form method="post">
  <button name="statuss" value="success">Veiksmīgs</button>
  <button name="statuss" value="failed">Neveiksmīgs</button>
  <button name="statuss" value="cancelled">Atcelts</button>
</form>"""


@app.post("/refunds")
def refunds():
    dati = ienakosie()
    if dati.get("payment_id") not in maksajumi:
        return jsonify(refund_id=None, status="failed"), 404
    return jsonify(refund_id="REF-" + secrets.token_hex(8), status="success")


# ------------------------------------------------------------------ piegāde
@app.post("/shipments")
def shipments():
    dati = ienakosie()
    tracking = "LV" + secrets.token_hex(5).upper()
    sutijumi[tracking] = dati
    return jsonify(tracking_number=tracking)


@app.route("/sutijumi", methods=["GET", "POST"])
def sutijumu_saraksts():
    if request.method == "POST":
        tracking = request.form.get("tracking_number", "")
        statuss = request.form.get("statuss")
        if tracking not in sutijumi or statuss not in ("delivered", "failed"):
            abort(400)
        nosutit_pazinojumu(f"{LIETOTNES_ADRESE}/api/piegade/statuss",
                           {"tracking_number": tracking, "status": statuss})
        sutijumi[tracking]["_statuss"] = statuss
        return redirect("/sutijumi")
    rindas = "".join(
        f"<tr><td>{html.escape(t)}</td><td>{html.escape(str(d.get('order_id')))}</td>"
        f"<td>{html.escape(str(d.get('_statuss', 'ceļā')))}</td><td><form method=post>"
        f"<input type=hidden name=tracking_number value='{html.escape(t)}'>"
        f"<button name=statuss value=delivered>Piegādāts</button>"
        f"<button name=statuss value=failed>Neizdevās</button></form></td></tr>"
        for t, d in sutijumi.items()
    )
    return f"""<!doctype html><meta charset="utf-8"><title>Piegādes imitācija</title>
<h1>Sūtījumi</h1><table border=1 cellpadding=4>
<tr><th>Izsekošanas nr.</th><th>Pasūtījums</th><th>Statuss</th><th></th></tr>{rindas}</table>"""


@app.get("/veseliba")
def veseliba():
    return jsonify(statuss="ok")
