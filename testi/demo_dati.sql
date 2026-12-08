-- Testa dati katalogam (B3 testēšanas bibliotēka, PKV 3. tabula).
-- Ielāde:  docker compose exec -T db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" lietotne' < testi/demo_dati.sql
SET NAMES utf8mb4;

INSERT INTO kategorijas (id, nosaukums, virskategorijas_id, kartas_nr) VALUES
  (1, 'Elektronika', NULL, 1),
  (2, 'Viedtālruņi', 1, 1),
  (3, 'Austiņas', 1, 2),
  (4, 'Mājai', NULL, 2),
  (5, 'Virtuve', 4, 1);

INSERT INTO preces (kods, nosaukums, kategorijas_id, apraksts, cena_bez_pvn, pvn_likme, atlikums, rezervets, pieejams) VALUES
  ('TEL-001', 'Viedtālrunis Alfa 128 GB', 2, 'Viedtālrunis ar 6,1" ekrānu un 128 GB atmiņu.', 329.00, 21.00, 15, 0, 'Jā'),
  ('TEL-002', 'Viedtālrunis Beta 256 GB', 2, 'Viedtālrunis ar 6,7" ekrānu un 256 GB atmiņu.', 499.00, 21.00, 4, 0, 'Jā'),
  ('AUS-001', 'Bezvadu austiņas Gamma', 3, 'Bluetooth austiņas ar trokšņu slāpēšanu.', 79.99, 21.00, 30, 0, 'Jā'),
  ('AUS-002', 'Vadu austiņas Delta', 3, 'Klasiskas 3,5 mm austiņas.', 14.50, 21.00, 0, 0, 'Jā'),
  ('VIR-001', 'Elektriskā tējkanna 1,7 l', 5, 'Tējkanna ar temperatūras regulēšanu.', 39.90, 21.00, 12, 0, 'Jā'),
  ('VIR-002', 'Pavārgrāmata "Latviešu virtuve"', 5, 'Grāmata ar 120 receptēm.', 18.00, 12.00, 8, 0, 'Jā'),
  ('VIR-003', 'Vecā kafijas kanna', 5, 'Vairs netiek tirgota.', 25.00, 21.00, 3, 0, 'Nē');

-- Demonstrācijas administrators (TIKAI izstrādes vidē!): admin@lietotne.lv / Admins123
-- Produkcijā administratoru izveido ar: docker compose exec lietotne python -m uzdevumi.izveidot_adminu
INSERT INTO lietotaji (loma, vards, uzvards, epasts, paroles_hash, piekrisana, statuss, neveiksmigi_meginajumi, jamaina_parole)
VALUES ('administrators', 'Demo', 'Administrators', 'admin@lietotne.lv',
        '$2b$12$VSmGjUf20Oxl2N2GiyOJGu4iHW1AD2EnW36BQZ8d482FIPTijBmPe', 1, 'aktivs', 0, 0);
