# Interneta veikals "Lietotne" — backend

Python 3.12 · Flask (WSGI, MVC) · SQLAlchemy 2.0 + PyMySQL · MySQL 8.0 · Gunicorn · Docker Compose

Projektējums: PPA-LIETOTNE 1.0, prasības: PPS-LIETOTNE 3.0, konfigurācijas vienumi: PKV 1.0 (`/docs`).

## Direktoriju struktūra (PPA 4. tabula)

```
/
├── app/
│   ├── wsgi.py              WSGI ieejas punkts: vispārīgais limits → sesija → CSRF
│   ├── db.py                SQLAlchemy Engine + Sesija (sessionmaker)
│   ├── Kontrolieri/         M1–M9 kontrolieri (Flask Blueprint katram modulim)
│   ├── Modeli/              ORM klases — viena klase = viena DB tabula (14)
│   ├── Servisi/             K1–K4: Auth, Csrf, Limitators, EpastaServiss, Zurnals
│   └── Adapteri/            ApmaksasAdapteris, Paraksts (HMAC-SHA256)
├── config/config.py         iestatījumi no vides mainīgajiem
├── skati/                   Jinja2 HTML šabloni (L01–L12, admin/ L20–L22) un 7 e-pasta šabloni
├── public/                  statiskie faili: css/stils.css, js/lietotne.js (WhiteNoise, /static/...)
├── sql/init.sql             DB shēma, sākotnējie dati, DB lietotāja tiesības
├── uzdevumi/                ieeja.sh, planotajs.py (K4), izveidot_adminu.py, dublesana.sh
├── imitacija/               apmaksas un piegādes API imitācija (atsevišķs konteiners)
├── testi/                   shēmas audits, API dūmu tests, demo dati (B3)
├── docs/                    PPS, PPA, PKV (B2)
├── storage/                 Docker volume: preču attēli (nav KV)
├── Dockerfile, docker-compose.yml, requirements.txt, .env.example
```

## Palaišana

```bash
cp .env.example .env          # aizpildīt MYSQL_*, SESIJAS_ATSLEGA, HMAC_ATSLEGA
docker compose up -d --build
docker compose exec lietotne python -m uzdevumi.izveidot_adminu
curl http://localhost:8000/api/veseliba
```

Demo katalogs un demo administrators (pēc izvēles):

```bash
docker compose exec -T db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" lietotne' < testi/demo_dati.sql
```

Demo administrators: **admin@lietotne.lv / Admins123** (tikai izstrādes vidē).

| Serviss    | Adrese                  | Piezīmes                               |
|------------|-------------------------|----------------------------------------|
| lietotne   | http://localhost:8000   | API                                    |
| epasts     | http://localhost:8025   | Mailpit – visi nosūtītie e-pasti       |
| imitacija  | http://localhost:8001   | apmaksas lapa, `/sutijumi` – piegādes  |
| db         | — (tikai iekšējā tīklā) | MySQL 8.0, volume `db_dati`            |

`init.sql` izpildās tikai pirmajā palaišanā (tukšs volume). Lai to izpildītu no jauna:
`docker compose down -v` (dzēš visus datus!).

## Pārbaudes

```bash
docker compose exec lietotne python -m testi.shemas_parbaude   # init.sql ↔ ORM modeļi
docker compose exec lietotne python -m testi.api_parbaude      # 63 API un lapu pārbaudes (vajag demo datus)
```

## Lietotāja saskarne

Lapas attēlo serveris (Flask + Jinja2, `/skati`), darbības (grozs, formas) neliels
JavaScript izpilda caur to pašu JSON API. Izkārtojums ir adaptīvs no 360 px.

| Logs | Adrese                    | Saturs                                                   |
|------|---------------------------|----------------------------------------------------------|
| L01  | /                         | Sākumlapa: meklēšana, kategorijas, preces piedāvājumā    |
| L02  | /preces                   | Preču saraksts: filtri, kārtošana, lapošana (P2.1, P2.2) |
| L03  | /prece/{kods}             | Preces kartīte, pievienošana grozam (P3.1)               |
| L04  | /grozs                    | Pirkumu grozs: daudzuma maiņa, summas (P3.2)             |
| L05  | /pieslegties              | Pieslēgšanās (P1.2); administrators nonāk L20            |
| L06  | /registreties             | Reģistrācija (P1.1)                                      |
| L07  | /aizmirsta-parole, /parole/jauna | Paroles atjaunošana ar saiti e-pastā (P1.5)       |
| L08  | /noformet                 | Pasūtījuma noformēšana ar soļu indikatoru (P4.1)         |
| L09  | imitācija :8001/maksat/…  | Ārējās apmaksas sistēmas lapa (imitācija)                |
| L10  | /apmaksa/rezultats        | Apmaksas rezultāts, atkārtota apmaksa (P5.1, P5.2)       |
| L11  | /konts                    | Mani dati (P1.3), paroles maiņa, pasūtījumu vēsture (P6.3) |
| L12  | /pasutijums/{numurs}      | Detaļas, apmaksa, atcelšana (P4.2), „Pasūtījums saņemts” |
| L20  | /admin                    | Kopsavilkums: pasūtījumi pa statusiem, atlikumi          |
| L21  | /admin/preces             | Preču saraksts, meklēšana, dzēšana (P7.3)                |
| L22  | /admin/preces/jauna, …/labot | Preces forma ar attēla augšupielādi (P7.1, P7.2)      |

### Pasūtījuma dzīves cikls (demonstrācijai)

1. Pircējs noformē pasūtījumu (L08) - statuss **Gaida apmaksu**, preces rezervētas.
2. Imitācijas lapā (L09) izvēlas *Veiksmīgs* / *Neveiksmīgs* / *Atcelts*; imitācija nosūta
   ar HMAC parakstītu rezultātu uz `/api/apmaksa/rezultats`. Veiksmīgs - **Apmaksāts**.
3. K4 plānotājs (ik `PLANOTAJA_INTERVALS` s) apmaksātos nodod piegādei - **Pasūtījums ir ceļā**,
   atlikums samazinās.
4. Pircējs L12 nospiež **„Pasūtījums saņemts”** - **Piegādāts**.
5. Līdz nodošanai piegādei pircējs var pasūtījumu atcelt; apmaksātam tiek veikta atmaksa.
   Neapmaksāti pasūtījumi tiek atcelti automātiski pēc 24 h.

Visi e-pasti redzami Mailpit: http://localhost:8025.

Drošība: HTML lapām tiek sūtīta `Content-Security-Policy` (tikai pašas vietnes skripti,
bez iekļautiem skriptiem); Jinja automātiski ekranē izvadi, JS datus ievieto tikai ar
`textContent`; CSRF žetons ir `<meta name="csrf-token">` tagā.

Lokāli atver **http://localhost:8000** (nevis https - TLS nodrošina ārējs starpnieks).

## API

Visiem POST/PATCH/DELETE pieprasījumiem vajag galveni `X-CSRF-Token` (iegūst ar `GET /api/csrf`).

| Metode | Ceļš                          | Prasība | Apraksts                                      |
|--------|-------------------------------|---------|-----------------------------------------------|
| GET    | /api/csrf                     | K1      | CSRF žetons sesijai                           |
| GET    | /api/veseliba                 | 2.3.4.  | Veselības pārbaude (DB savienojums)           |
| POST   | /api/lietotaji/registret      | P1.1    | Reģistrācija (limits 5/h no IP)               |
| POST   | /api/lietotaji/pieslegties    | P1.2    | Pieslēgšanās (limits 10/min, bloķēšana pēc 5) |
| POST   | /api/lietotaji/atslegties     | P1.2    | Atslēgšanās                                   |
| GET    | /api/lietotaji/es             | L11     | Pieslēgtā lietotāja dati                      |
| PATCH  | /api/lietotaji/es             | P1.3    | Datu labošana                                 |
| POST   | /api/lietotaji/parole         | P1.3    | Paroles maiņa                                 |
| POST   | /api/lietotaji/parole/atjaunot| P1.5    | Saite e-pastā (limits 3/h pēc IP un e-pasta)  |
| POST   | /api/lietotaji/parole/jauna   | P1.5    | Jaunā parole ar žetonu                        |
| GET    | /api/kategorijas              | P2.1    | Kategoriju koks                               |
| GET    | /api/preces                   | P2.1–2  | `kategorija`, `kartot`, `lapa`, `q`, `cena_no`, `cena_lidz` |
| GET    | /api/preces/{kods}            | P2.1    | Preces kartīte                                |
| GET    | /api/preces/{kods}/attels     | P2.1    | Preces attēls                                 |
| GET    | /api/grozs                    | P3.2    | Groza saturs un summas                        |
| POST   | /api/grozs                    | P3.1    | `{"kods": "TEL-001", "daudzums": 2}`          |
| PATCH  | /api/grozs/{kods}             | P3.2    | `{"daudzums": 0..99}` (0 – izņemt)            |
| DELETE | /api/grozs/{kods}             | P3.2    | Izņemt preci                                  |
| POST   | /api/pasutijumi               | P4.1    | Pasūtījums no groza; atbildē apmaksas URL     |
| POST   | /api/pasutijumi/{nr}/apmaksa  | P5.1    | Atkārtota apmaksa                             |
| POST   | /api/pasutijumi/{nr}/atcelt   | P4.2    | Atcelšana (+ atmaksa, ja apmaksāts)           |
| POST   | /api/pasutijumi/{nr}/sanemts  | P6.2*   | Pircējs apstiprina saņemšanu                  |
| POST   | /api/apmaksa/rezultats        | P5.2    | Ārējās sistēmas paziņojums (HMAC, bez CSRF)   |
| POST   | /api/admin/preces             | P7.1    | multipart: lauki + `attels` (JPG/PNG ≤ 2 MB)  |
| POST   | /api/admin/preces/{kods}      | P7.2    | multipart; `nonemt_attelu=1` noņem attēlu     |
| DELETE | /api/admin/preces/{kods}      | P7.3    | Dzēš vai atzīmē kā nepieejamu                 |

Piemērs ar curl:

```bash
C=/tmp/sikdatnes
T=$(curl -s -c $C -b $C localhost:8000/api/csrf | python3 -c 'import sys,json;print(json.load(sys.stdin)["csrf_zetons"])')
curl -s -c $C -b $C -H "X-CSRF-Token: $T" -H 'Content-Type: application/json' \
     -d '{"kods":"TEL-001","daudzums":1}' localhost:8000/api/grozs
```

## Atkāpes no PPA (jānoformē izmaiņu pieprasījumos, PKV 3. nod.)

| Nr. | Izmaiņa | Iemesls |
|-----|---------|---------|
| 1 | Tīmekļa ietvars Flask + Jinja2 | PPA ietvaru nenosauc; WSGI, strādā ar Gunicorn un WhiteNoise |
| 2 | `zurnals.lietotaja_id` ON DELETE SET NULL | Ar RESTRICT P1.4 konta dzēšana nebūtu iespējama |
| 3 | UNIQUE (lietotaja_id, preces_id) un (sesijas_id, preces_id) tabulā `groza_ieraksti` | Viena prece grozā - viena rinda |
| 4 | Vienkāršota piegāde (M6): bez piegādātāja API un izsekošanas numura; K4 nodod piegādei, pircējs apstiprina saņemšanu L12 | Pasūtītāja lēmums; P6.2 avots - pircējs, nevis piegādātājs |
| 5 | Preces kods: tikai `A-Z a-z 0-9 . _ -` | Kods tiek izmantots URL adresēs |
| 6 | `PLANOTAJA_INTERVALS` vides mainīgais (noklusēti 300 s) | Demonstrācijā 60 s |

## Nākamās iterācijas

M8 pasūtījumu pārvaldība un pārskats (L24–L26, CSV) → M9 konfigurācija (L23, L27, L28) →
M1 P1.4 konta dzēšana.
