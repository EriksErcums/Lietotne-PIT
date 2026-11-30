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
│   └── Adapteri/            ApmaksasAdapteris, PiegadesAdapteris (nākamā iterācija)
├── config/config.py         iestatījumi no vides mainīgajiem
├── skati/epasts/            e-pasta šabloni (HTML logi L01–L28 – vēlāk)
├── public/                  statiskie faili (WhiteNoise, /static/...)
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

Demo katalogs (pēc izvēles):

```bash
docker compose exec -T db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" lietotne' < testi/demo_dati.sql
```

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
docker compose exec lietotne python -m testi.api_parbaude      # 33 API pārbaudes (vajag demo datus)
```

## API (1. iterācija)

Visiem POST/PATCH/DELETE pieprasījumiem vajag galveni `X-CSRF-Token` (iegūst ar `GET /api/csrf`).

| Metode | Ceļš                          | Prasība | Apraksts                                      |
|--------|-------------------------------|---------|-----------------------------------------------|
| GET    | /api/csrf                     | K1      | CSRF žetons sesijai                           |
| GET    | /api/veseliba                 | 2.3.4.  | Veselības pārbaude (DB savienojums)           |
| POST   | /api/lietotaji/registret      | P1.1    | Reģistrācija (limits 5/h no IP)               |
| POST   | /api/lietotaji/pieslegties    | P1.2    | Pieslēgšanās (limits 10/min, bloķēšana pēc 5) |
| POST   | /api/lietotaji/atslegties     | P1.2    | Atslēgšanās                                   |
| GET    | /api/lietotaji/es             | L11     | Pieslēgtā lietotāja dati                      |
| POST   | /api/lietotaji/parole         | P1.3    | Paroles maiņa                                 |
| GET    | /api/kategorijas              | P2.1    | Kategoriju koks                               |
| GET    | /api/preces                   | P2.1–2  | `kategorija`, `kartot`, `lapa`, `q`, `cena_no`, `cena_lidz` |
| GET    | /api/preces/{kods}            | P2.1    | Preces kartīte                                |
| GET    | /api/preces/{kods}/attels     | P2.1    | Preces attēls                                 |
| GET    | /api/grozs                    | P3.2    | Groza saturs un summas                        |
| POST   | /api/grozs                    | P3.1    | `{"kods": "TEL-001", "daudzums": 2}`          |
| PATCH  | /api/grozs/{kods}             | P3.2    | `{"daudzums": 0..99}` (0 – izņemt)            |
| DELETE | /api/grozs/{kods}             | P3.2    | Izņemt preci                                  |

Piemērs ar curl:

```bash
C=/tmp/sikdatnes
T=$(curl -s -c $C -b $C localhost:8000/api/csrf | python3 -c 'import sys,json;print(json.load(sys.stdin)["csrf_zetons"])')
curl -s -c $C -b $C -H "X-CSRF-Token: $T" -H 'Content-Type: application/json' \
     -d '{"kods":"TEL-001","daudzums":1}' localhost:8000/api/grozs
```

## Nākamās iterācijas

M4 pasūtījumi (FOR UPDATE transakcija) → M5 apmaksa + ApmaksasAdapteris → M6 piegāde + K4 →
M1 P1.3–P1.5 → M7–M9 administrēšana → HTML skati L01–L28.
