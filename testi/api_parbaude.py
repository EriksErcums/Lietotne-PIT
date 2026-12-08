"""API un lapu dūmu tests (B3 testēšanas bibliotēka).

Prasa tukšu DB ar /sql/init.sql un /testi/demo_dati.sql.
Palaišana konteinerā (DB tiek mainīta - tikai izstrādes vidē!):
    docker compose exec lietotne python -m testi.api_parbaude
"""
import sys
import uuid
from decimal import Decimal

from app.wsgi import izveidot_lietotni

rezultati: list[tuple[str, bool]] = []


def parbaude(nosaukums: str, nosacijums: bool) -> None:
    rezultati.append((nosaukums, bool(nosacijums)))
    print(("  OK  " if nosacijums else "  KĻŪDA ") + nosaukums)


def klients():
    lietotne = izveidot_lietotni(parbaudit_konfiguraciju=False)
    lietotne.config["TESTING"] = True
    k = lietotne.test_client()
    k.environ_base["REMOTE_ADDR"] = f"10.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}.1"
    return k


def csrf(k) -> dict:
    return {"X-CSRF-Token": k.get("/api/csrf", base_url="https://localhost").get_json()["csrf_zetons"]}


def main() -> int:
    B = "https://localhost"
    k = klients()
    epasts = f"janis.{uuid.uuid4().hex[:8]}@example.com"

    print("Kopīgie mehānismi")
    parbaude("veselības pārbaude 200", k.get("/api/veseliba", base_url=B).status_code == 200)
    r = k.post("/api/lietotaji/registret", json={}, base_url=B)
    parbaude("POST bez CSRF žetona -> 403", r.status_code == 403)
    parbaude("/api/lietotaji/es bez sesijas -> 401", k.get("/api/lietotaji/es", base_url=B).status_code == 401)
    h = csrf(k)

    print("P1.1 reģistrācija")
    r = k.post("/api/lietotaji/registret", base_url=B, headers=h, json={
        "vards": "", "uzvards": "Bērziņš", "epasts": "nav-epasts", "parole": "abc",
        "parole2": "abc", "talrunis": "2612", "adrese_indekss": "1001",
    })
    kl = r.get_json().get("kludas", {})
    parbaude("nekorekti dati -> 422 ar lauku kļūdām",
             r.status_code == 422 and {"vards", "epasts", "parole", "talrunis", "adrese_indekss", "piekrisana"} <= set(kl))
    pareizi = {
        "vards": "Jānis", "uzvards": "Bērziņš", "epasts": epasts, "parole": "Parole123",
        "parole2": "Parole123", "talrunis": "+37126123456", "adrese_iela": "Liela iela 1-2",
        "adrese_pilseta": "Liepāja", "adrese_indekss": "LV-3401", "piekrisana": True,
    }
    r = k.post("/api/lietotaji/registret", base_url=B, headers=h, json=pareizi)
    parbaude("korekta reģistrācija -> 201", r.status_code == 201)
    r = k.post("/api/lietotaji/registret", base_url=B, headers=h, json={**pareizi, "epasts": epasts.upper()})
    parbaude("tas pats e-pasts (cits reģistrs) -> 409", r.status_code == 409)

    print("P2.1 / P2.2 katalogs")
    koks = k.get("/api/kategorijas", base_url=B).get_json()["kategorijas"]
    parbaude("kategoriju koks ar apakškategorijām",
             koks[0]["nosaukums"] == "Elektronika" and len(koks[0]["apakskategorijas"]) == 2)
    r = k.get("/api/preces?kategorija=1&kartot=cena_dilstosi", base_url=B).get_json()
    parbaude("virskategorija ietver apakškategoriju preces (4)", r["kopa"] == 4)
    parbaude("kārtošana pēc cenas dilstoši", r["preces"][0]["kods"] == "TEL-002")
    parbaude("cena ar PVN 499.00 × 1.21 = 603.79", r["preces"][0]["cena_ar_pvn"] == "603.79")
    r = k.get("/api/preces?q=AUSTIŅAS", base_url=B).get_json()
    parbaude("meklēšana neatkarīga no reģistra (2)", r["kopa"] == 2)
    parbaude("nepieejama prece nav redzama", k.get("/api/preces/VIR-003", base_url=B).status_code == 404)
    parbaude("q='a' -> 400", k.get("/api/preces?q=a", base_url=B).status_code == 400)
    parbaude("cena_no > cena_lidz -> 400", k.get("/api/preces?cena_no=10&cena_lidz=5", base_url=B).status_code == 400)
    parbaude("SQL injekcija kārtošanā tiek ignorēta",
             k.get("/api/preces?kartot=id;DROP%20TABLE%20preces", base_url=B).get_json()["kartot"] == "nosaukums")
    r = k.get("/api/preces?q=%25", base_url=B)
    parbaude("'%' meklēšanā tiek ekranēts", r.status_code == 400 or r.get_json()["kopa"] == 0)

    print("P3.1 / P3.2 grozs (nereģistrēts lietotājs)")
    r = k.post("/api/grozs", base_url=B, headers=h, json={"kods": "TEL-002", "daudzums": 3})
    parbaude("pievienot 3 gab. -> 201", r.status_code == 201)
    r = k.post("/api/grozs", base_url=B, headers=h, json={"kods": "TEL-002", "daudzums": 2})
    parbaude("pārsniedz atlikumu (4) -> 409", r.status_code == 409 and "Pieejams: 4" in r.get_json()["kludas"]["daudzums"])
    parbaude("prece bez atlikuma -> 409",
             k.post("/api/grozs", base_url=B, headers=h, json={"kods": "AUS-002", "daudzums": 1}).status_code == 409)
    parbaude("daudzums 100 -> 422",
             k.post("/api/grozs", base_url=B, headers=h, json={"kods": "AUS-001", "daudzums": 100}).status_code == 422)
    k.post("/api/grozs", base_url=B, headers=h, json={"kods": "VIR-002", "daudzums": 1})
    g = k.get("/api/grozs", base_url=B).get_json()["grozs"]
    sagaidams_ar = Decimal("603.79") * 3 + Decimal("20.16")
    parbaude(f"kopsumma ar PVN {sagaidams_ar}", Decimal(g["kopsumma_ar_pvn"]) == sagaidams_ar)
    parbaude("summa bez PVN + PVN = kopsumma",
             Decimal(g["summa_bez_pvn"]) + Decimal(g["pvn_summa"]) == Decimal(g["kopsumma_ar_pvn"]))
    r = k.patch("/api/grozs/VIR-002", base_url=B, headers=h, json={"daudzums": 0})
    parbaude("daudzums 0 izņem preci", r.status_code == 200 and len(r.get_json()["grozs"]["rindas"]) == 1)

    print("P1.2 pieslēgšanās")
    r = k.post("/api/lietotaji/pieslegties", base_url=B, headers=h, json={"epasts": epasts, "parole": "Nepareiza1"})
    parbaude("nepareiza parole -> 401", r.status_code == 401)
    r = k.post("/api/lietotaji/pieslegties", base_url=B, headers=h, json={"epasts": "nav@example.com", "parole": "X"})
    parbaude("nezināms e-pasts -> tāds pats 401 paziņojums",
             r.status_code == 401 and r.get_json()["kluda"] == "Nepareizs e-pasts vai parole.")
    r = k.post("/api/lietotaji/pieslegties", base_url=B, headers=h, json={"epasts": epasts, "parole": "Parole123"})
    parbaude("pareiza parole -> 200", r.status_code == 200)
    parbaude("vecais CSRF žetons pēc pieslēgšanās nederīgs (jauna sesija)",
             k.post("/api/grozs", base_url=B, headers=h, json={"kods": "AUS-001"}).status_code == 403)
    h = csrf(k)
    g = k.get("/api/grozs", base_url=B).get_json()["grozs"]
    parbaude("sesijas grozs apvienots ar pircēja grozu", g["rindas"][0]["kods"] == "TEL-002" and g["precu_skaits"] == 3)
    parbaude("/api/lietotaji/es pēc pieslēgšanās", k.get("/api/lietotaji/es", base_url=B).get_json()["lietotajs"]["epasts"] == epasts)

    print("P1.3 datu labošana")
    r = k.patch("/api/lietotaji/es", base_url=B, headers=h, json={**pareizi, "adrese_pilseta": "Rīga", "talrunis": "123"})
    parbaude("nekorekts tālrunis -> 422", r.status_code == 422 and "talrunis" in r.get_json()["kludas"])
    r = k.patch("/api/lietotaji/es", base_url=B, headers=h, json={**pareizi, "adrese_pilseta": "Rīga"})
    parbaude("datu labošana -> 200", r.status_code == 200 and r.get_json()["lietotajs"]["adrese_pilseta"] == "Rīga")

    print("HTML logi (L01-L06, L11)")
    for cels, kods in (("/", 200), ("/preces?kategorija=1", 200), ("/prece/TEL-001", 200),
                       ("/grozs", 200), ("/konts", 200), ("/prece/NAV-TADA", 404), ("/preces?q=a", 400)):
        r = k.get(cels, base_url=B)
        parbaude(f"GET {cels} -> {kods} HTML", r.status_code == kods and r.mimetype == "text/html")
    r = k.get("/", base_url=B)
    parbaude("CSP galvene HTML lapām", "script-src 'self'" in r.headers.get("Content-Security-Policy", ""))
    parbaude("CSRF žetons lapas meta tagā", b'name="csrf-token" content="' + h["X-CSRF-Token"].encode() + b'"' in r.data)
    parbaude("galvenē groza skaits 3", b'data-groza-skaits aria-label="preces groz' in r.data and b">3</span>" in r.data)
    r = k.get("/prece/TEL-001", base_url=B)
    parbaude("cena ar PVN formātā 398,09 EUR", "398,09 EUR" in r.get_data(as_text=True))

    print("P4.1 / P4.2 pasūtījumi, P5.2 apmaksas galapunkts")
    r = k.post("/api/pasutijumi", base_url=B, headers=h, json={"piegades_veida_id": 1})
    parbaude("pasūtījums bez obligātajiem laukiem -> 422",
             r.status_code == 422 and {"sanemejs", "talrunis", "adrese_indekss", "apmaksas_veids"} <= set(r.get_json()["kludas"]))
    pasutijuma_dati = {"piegades_veida_id": 2, "sanemejs": "Jānis Bērziņš", "talrunis": "+37126123456",
                       "adrese_iela": "Liela iela 1-2", "adrese_pilseta": "Liepāja", "adrese_indekss": "LV-3401",
                       "apmaksas_veids": "karte"}
    r = k.post("/api/pasutijumi", base_url=B, headers=h, json=pasutijuma_dati)
    numurs = (r.get_json() or {}).get("numurs", "")
    parbaude("pasūtījums izveidots, numurs GGGG-NNNNNN",
             r.status_code == 201 and len(numurs) == 11 and numurs[4] == "-")
    parbaude("pēc pasūtījuma grozs tukšs", k.get("/api/grozs", base_url=B).get_json()["grozs"]["rindas"] == [])
    parbaude("tukšs grozs -> 409", k.post("/api/pasutijumi", base_url=B, headers=h, json=pasutijuma_dati).status_code == 409)
    r = k.get(f"/pasutijums/{numurs}", base_url=B)
    parbaude("L12 pasūtījuma detaļas -> 200", r.status_code == 200 and numurs in r.get_data(as_text=True))
    citi = klients()
    parbaude("cits lietotājs neredz pasūtījumu", citi.get(f"/pasutijums/{numurs}", base_url=B).status_code == 302)
    r = k.post("/api/apmaksa/rezultats", base_url=B, json={"order_id": numurs, "payment_id": "X",
                                                           "status": "success", "amount": "1", "signature": "0" * 64})
    parbaude("apmaksas rezultāts ar nederīgu parakstu -> 400", r.status_code == 400)
    r = k.post(f"/api/pasutijumi/{numurs}/atcelt", base_url=B, headers=h)
    parbaude("pasūtījuma atcelšana -> 200", r.status_code == 200)
    parbaude("atkārtota atcelšana -> 409", k.post(f"/api/pasutijumi/{numurs}/atcelt", base_url=B, headers=h).status_code == 409)
    parbaude("saņemšana atceltam -> 409", k.post(f"/api/pasutijumi/{numurs}/sanemts", base_url=B, headers=h).status_code == 409)
    r = k.get("/konts", base_url=B)
    parbaude("pasūtījums redzams vēsturē L11", numurs in r.get_data(as_text=True))
    parbaude("pircējs nevar izmantot admin API -> 403",
             k.post("/api/admin/preces", base_url=B, headers=h, data={"kods": "X"}).status_code == 403)
    parbaude("pircējam admin lapa -> 403", k.get("/admin/preces", base_url=B).status_code == 403)

    print("P1.5 paroles atjaunošana")
    r1 = k.post("/api/lietotaji/parole/atjaunot", base_url=B, headers=h, json={"epasts": epasts})
    r2 = k.post("/api/lietotaji/parole/atjaunot", base_url=B, headers=h, json={"epasts": "nav.tads@example.com"})
    parbaude("vienāda atbilde esošam un neesošam e-pastam",
             r1.status_code == r2.status_code == 200 and r1.get_json() == r2.get_json())
    r = k.post("/api/lietotaji/parole/jauna", base_url=B, headers=h,
               json={"zetons": "a" * 64, "parole": "Jauna1234", "parole2": "Jauna1234"})
    parbaude("nederīgs žetons -> 400", r.status_code == 400)
    parbaude("L07 nederīga saite -> 400", k.get("/parole/jauna?zetons=abc", base_url=B).status_code == 400)

    k.post("/api/lietotaji/atslegties", base_url=B, headers=h)
    r = k.get("/konts", base_url=B)
    parbaude("/konts bez sesijas -> pāradresācija uz L05",
             r.status_code == 302 and "/pieslegties?atpakal=/konts" in r.headers["Location"])
    parbaude("pēc atslēgšanās grozs tukšs", k.get("/api/grozs", base_url=B).get_json()["grozs"]["rindas"] == [])

    print("P1.2 konta bloķēšana pēc 5 mēģinājumiem")
    k2 = klients()
    h2 = csrf(k2)
    for _ in range(5):
        k2.post("/api/lietotaji/pieslegties", base_url=B, headers=h2, json={"epasts": epasts, "parole": "Nepareiza1"})
    r = k2.post("/api/lietotaji/pieslegties", base_url=B, headers=h2, json={"epasts": epasts, "parole": "Parole123"})
    parbaude("6. mēģinājums (arī ar pareizu paroli) -> 423", r.status_code == 423)

    print("PPS 3.2.2. pieslēgšanās limits 10/min no IP")
    kodi = [
        k2.post("/api/lietotaji/pieslegties", base_url=B, headers=h2, json={"epasts": "x@example.com", "parole": "x"}).status_code
        for _ in range(4)  # kopā ar iepriekšējiem 6 -> 10 atļauti
    ]
    r = k2.post("/api/lietotaji/pieslegties", base_url=B, headers=h2, json={"epasts": "x@example.com", "parole": "x"})
    parbaude("11. pieprasījums -> 429 ar Retry-After",
             kodi[-1] == 401 and r.status_code == 429 and int(r.headers["Retry-After"]) > 0)
    parbaude("429 paziņojums latviski", "Pārāk daudz pieprasījumu" in r.get_json()["kluda"])

    kludainas = [n for n, ok in rezultati if not ok]
    print(f"\n{len(rezultati) - len(kludainas)}/{len(rezultati)} pārbaudes izdevās.")
    return 1 if kludainas else 0


if __name__ == "__main__":
    sys.exit(main())
