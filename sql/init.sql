-- =====================================================================
-- Interneta veikals "Lietotne" - datu bāzes shēma (PPA-LIETOTNE 1.0, 3. nod.)
-- MySQL 8.0, InnoDB, utf8mb4 / utf8mb4_0900_ai_ci
--
-- Izpilda MySQL konteiners vienreiz, pirmajā palaišanā
-- (/docker-entrypoint-initdb.d). SQLAlchemy modeļi (/app/Modeli) šo
-- shēmu tikai atspoguļo; Alembic netiek lietots.
-- Atbilstību modeļiem pārbauda testi/shemas_parbaude.py.
-- =====================================================================

SET NAMES utf8mb4;
SET time_zone = '+00:00';

-- Datu bāzi un lietotāju 'lietotne' izveido MySQL attēls no vides
-- mainīgajiem MYSQL_DATABASE / MYSQL_USER / MYSQL_PASSWORD (.env).
-- Attēls lietotājam piešķir ALL tiesības - šeit tās samazinām līdz
-- SELECT, INSERT, UPDATE, DELETE (bez DDL), PPA 2.3.3.
USE lietotne;

-- ---------------------------------------------------------------------
-- 20. tabula. lietotaji - pircēju un administratoru konti (P1, P9.3)
-- ---------------------------------------------------------------------
CREATE TABLE lietotaji (
    id                     INT UNSIGNED      NOT NULL AUTO_INCREMENT,
    loma                   ENUM('pircejs','administrators') NOT NULL,
    vards                  VARCHAR(30)       NOT NULL,
    uzvards                VARCHAR(30)       NOT NULL,
    epasts                 VARCHAR(100)      NOT NULL,
    paroles_hash           VARCHAR(255)      NOT NULL,
    talrunis               VARCHAR(12)       NULL,
    adrese_iela            VARCHAR(100)      NULL,
    adrese_pilseta         VARCHAR(50)       NULL,
    adrese_indekss         VARCHAR(7)        NULL,
    piekrisana             TINYINT(1)        NOT NULL DEFAULT 0,
    statuss                ENUM('aktivs','blokets') NOT NULL DEFAULT 'aktivs',
    neveiksmigi_meginajumi TINYINT UNSIGNED  NOT NULL DEFAULT 0,
    blokets_lidz           DATETIME          NULL,
    jamaina_parole         TINYINT(1)        NOT NULL DEFAULT 0,
    izveidots              DATETIME          NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_lietotaji_epasts (epasts)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------
-- 21. tabula. paroles_atjaunosana - vienreizējās saites (P1.5)
-- ---------------------------------------------------------------------
CREATE TABLE paroles_atjaunosana (
    id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
    lietotaja_id  INT UNSIGNED NOT NULL,
    zetona_hash   CHAR(64)     NOT NULL,
    derigs_lidz   DATETIME     NOT NULL,
    izmantots     TINYINT(1)   NOT NULL DEFAULT 0,
    PRIMARY KEY (id),
    UNIQUE KEY uq_paroles_atjaunosana_zetons (zetona_hash),
    CONSTRAINT fk_paroles_atjaunosana_lietotajs FOREIGN KEY (lietotaja_id)
        REFERENCES lietotaji (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------
-- 22. tabula. kategorijas - preču kategorijas (P9.1)
-- ---------------------------------------------------------------------
CREATE TABLE kategorijas (
    id                  INT UNSIGNED      NOT NULL AUTO_INCREMENT,
    nosaukums           VARCHAR(50)       NOT NULL,
    virskategorijas_id  INT UNSIGNED      NULL,
    kartas_nr           SMALLINT UNSIGNED NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_kategorijas_nosaukums (nosaukums),
    CONSTRAINT fk_kategorijas_virskategorija FOREIGN KEY (virskategorijas_id)
        REFERENCES kategorijas (id) ON DELETE RESTRICT,
    CONSTRAINT ck_kategorijas_kartas_nr CHECK (kartas_nr >= 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------
-- 23. tabula. preces - preču katalogs (P2, P7)
-- ---------------------------------------------------------------------
CREATE TABLE preces (
    id              INT UNSIGNED  NOT NULL AUTO_INCREMENT,
    kods            VARCHAR(15)   NOT NULL,
    nosaukums       VARCHAR(100)  NOT NULL,
    kategorijas_id  INT UNSIGNED  NOT NULL,
    apraksts        VARCHAR(2000) NULL,
    cena_bez_pvn    DECIMAL(10,2) NOT NULL,
    pvn_likme       DECIMAL(4,2)  NOT NULL,
    atlikums        INT UNSIGNED  NOT NULL DEFAULT 0,
    rezervets       INT UNSIGNED  NOT NULL DEFAULT 0,
    attels          VARCHAR(255)  NULL,
    pieejams        ENUM('Jā','Nē') NOT NULL DEFAULT 'Jā',
    PRIMARY KEY (id),
    UNIQUE KEY uq_preces_kods (kods),
    KEY ix_preces_nosaukums (nosaukums),
    CONSTRAINT fk_preces_kategorija FOREIGN KEY (kategorijas_id)
        REFERENCES kategorijas (id) ON DELETE RESTRICT,
    CONSTRAINT ck_preces_cena CHECK (cena_bez_pvn > 0),
    CONSTRAINT ck_preces_rezervets CHECK (rezervets <= atlikums)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------
-- 24. tabula. groza_ieraksti - pirkumu groza saturs (P3)
-- ---------------------------------------------------------------------
CREATE TABLE groza_ieraksti (
    id            INT UNSIGNED     NOT NULL AUTO_INCREMENT,
    lietotaja_id  INT UNSIGNED     NULL,
    sesijas_id    VARCHAR(64)      NULL,
    preces_id     INT UNSIGNED     NOT NULL,
    daudzums      TINYINT UNSIGNED NOT NULL,
    pievienots    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_grozs_lietotajs_prece (lietotaja_id, preces_id),
    UNIQUE KEY uq_grozs_sesija_prece (sesijas_id, preces_id),
    KEY ix_groza_ieraksti_sesijas_id (sesijas_id),
    CONSTRAINT fk_groza_ieraksti_lietotajs FOREIGN KEY (lietotaja_id)
        REFERENCES lietotaji (id) ON DELETE CASCADE,
    CONSTRAINT fk_groza_ieraksti_prece FOREIGN KEY (preces_id)
        REFERENCES preces (id) ON DELETE CASCADE,
    CONSTRAINT ck_groza_ieraksti_daudzums CHECK (daudzums BETWEEN 1 AND 99)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------
-- 25. tabula. piegadataji - piegādes pakalpojumu sniedzēji (P6, P9.2)
-- ---------------------------------------------------------------------
CREATE TABLE piegadataji (
    id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
    nosaukums   VARCHAR(50)  NOT NULL,
    api_adrese  VARCHAR(255) NOT NULL,
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------
-- 26. tabula. piegades_veidi - piegādes veidi un izmaksas (P9.2)
-- ---------------------------------------------------------------------
CREATE TABLE piegades_veidi (
    id              INT UNSIGNED  NOT NULL AUTO_INCREMENT,
    nosaukums       VARCHAR(50)   NOT NULL,
    izmaksas        DECIMAL(10,2) NOT NULL,
    aktivs          TINYINT(1)    NOT NULL DEFAULT 1,
    piegadataja_id  INT UNSIGNED  NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT fk_piegades_veidi_piegadatajs FOREIGN KEY (piegadataja_id)
        REFERENCES piegadataji (id) ON DELETE RESTRICT,
    CONSTRAINT ck_piegades_veidi_izmaksas CHECK (izmaksas >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------
-- 27. tabula. pasutijumi - pasūtījumi (P4, P5, P6, P8)
-- ---------------------------------------------------------------------
CREATE TABLE pasutijumi (
    id                 INT UNSIGNED  NOT NULL AUTO_INCREMENT,
    numurs             VARCHAR(12)   NOT NULL,
    lietotaja_id       INT UNSIGNED  NULL,
    izveidots          DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    statuss            ENUM('Jauns','Gaida apmaksu','Apmaksāts','Nosūtīts','Piegādāts','Atcelts')
                                     NOT NULL DEFAULT 'Jauns',
    piegades_veida_id  INT UNSIGNED  NOT NULL,
    piegades_izmaksas  DECIMAL(10,2) NOT NULL,
    sanemejs           VARCHAR(61)   NOT NULL,
    talrunis           VARCHAR(12)   NOT NULL,
    adrese             VARCHAR(170)  NOT NULL,
    apmaksas_veids     ENUM('karte','internetbanka') NOT NULL,
    summa_bez_pvn      DECIMAL(10,2) NOT NULL,
    pvn_summa          DECIMAL(10,2) NOT NULL,
    kopsumma           DECIMAL(10,2) NOT NULL,
    apmaksas_termins   DATETIME      NOT NULL,
    manuala_apstrade   TINYINT(1)    NOT NULL DEFAULT 0,
    PRIMARY KEY (id),
    UNIQUE KEY uq_pasutijumi_numurs (numurs),
    KEY ix_pasutijumi_izveidots (izveidots),
    KEY ix_pasutijumi_statuss (statuss),
    CONSTRAINT fk_pasutijumi_lietotajs FOREIGN KEY (lietotaja_id)
        REFERENCES lietotaji (id) ON DELETE RESTRICT,
    CONSTRAINT fk_pasutijumi_piegades_veids FOREIGN KEY (piegades_veida_id)
        REFERENCES piegades_veidi (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------
-- 28. tabula. pasutijuma_rindas - pasūtījuma preču saraksts (P4.1)
-- ---------------------------------------------------------------------
CREATE TABLE pasutijuma_rindas (
    id             INT UNSIGNED     NOT NULL AUTO_INCREMENT,
    pasutijuma_id  INT UNSIGNED     NOT NULL,
    preces_id      INT UNSIGNED     NOT NULL,
    daudzums       TINYINT UNSIGNED NOT NULL,
    cena_bez_pvn   DECIMAL(10,2)    NOT NULL,
    pvn_likme      DECIMAL(4,2)     NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT fk_pasutijuma_rindas_pasutijums FOREIGN KEY (pasutijuma_id)
        REFERENCES pasutijumi (id) ON DELETE RESTRICT,
    CONSTRAINT fk_pasutijuma_rindas_prece FOREIGN KEY (preces_id)
        REFERENCES preces (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------
-- 29. tabula. maksajumi - apmaksas un atmaksas darījumi (P5, P4.2)
-- ---------------------------------------------------------------------
CREATE TABLE maksajumi (
    id             INT UNSIGNED  NOT NULL AUTO_INCREMENT,
    pasutijuma_id  INT UNSIGNED  NOT NULL,
    arejais_id     VARCHAR(64)   NOT NULL,
    veids          ENUM('maksajums','atmaksa') NOT NULL,
    summa          DECIMAL(10,2) NOT NULL,
    rezultats      ENUM('veiksmigs','neveiksmigs','atcelts') NOT NULL,
    sanemts        DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_maksajumi_arejais_id (arejais_id),
    CONSTRAINT fk_maksajumi_pasutijums FOREIGN KEY (pasutijuma_id)
        REFERENCES pasutijumi (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------
-- 30. tabula. piegades - piegādes dati un izsekošana (P6)
-- ---------------------------------------------------------------------
CREATE TABLE piegades (
    id              INT UNSIGNED     NOT NULL AUTO_INCREMENT,
    pasutijuma_id   INT UNSIGNED     NOT NULL,
    piegadataja_id  INT UNSIGNED     NOT NULL,
    izsekosanas_nr  VARCHAR(30)      NULL,
    statuss         ENUM('pieprasita','nosutita','piegadata','neizdevas') NOT NULL DEFAULT 'pieprasita',
    meginajumi      TINYINT UNSIGNED NOT NULL DEFAULT 0,
    atjaunots       DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_piegades_pasutijums (pasutijuma_id),
    UNIQUE KEY uq_piegades_izsekosanas_nr (izsekosanas_nr),
    CONSTRAINT fk_piegades_pasutijums FOREIGN KEY (pasutijuma_id)
        REFERENCES pasutijumi (id) ON DELETE RESTRICT,
    CONSTRAINT fk_piegades_piegadatajs FOREIGN KEY (piegadataja_id)
        REFERENCES piegadataji (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------
-- 31. tabula. zurnals - auditācijas žurnāls (3.2.2.)
-- ---------------------------------------------------------------------
CREATE TABLE zurnals (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    laiks         DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    lietotaja_id  INT UNSIGNED    NULL,
    avots         ENUM('pircejs','administrators','sistema','apmaksa','piegadatajs') NOT NULL,
    objekta_tips  VARCHAR(30)     NOT NULL,
    objekta_id    INT UNSIGNED    NULL,
    darbiba       VARCHAR(50)     NOT NULL,
    detalas       VARCHAR(255)    NULL,
    ip_adrese     VARCHAR(45)     NULL,
    PRIMARY KEY (id),
    KEY ix_zurnals_laiks (laiks),
    -- SET NULL: pēc pircēja konta dzēšanas (P1.4) žurnāls paliek bez personas saites
    CONSTRAINT fk_zurnals_lietotajs FOREIGN KEY (lietotaja_id)
        REFERENCES lietotaji (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------
-- 32. tabula. konfiguracija - sistēmas parametri (3.2.3.)
-- ---------------------------------------------------------------------
CREATE TABLE konfiguracija (
    atslega   VARCHAR(50)  NOT NULL,
    vertiba   VARCHAR(255) NOT NULL,
    apraksts  VARCHAR(255) NULL,
    PRIMARY KEY (atslega)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------
-- 33. tabula. pieprasijumu_limiti - fiksēta laika loga skaitītāji (K1)
-- ---------------------------------------------------------------------
CREATE TABLE pieprasijumu_limiti (
    atslega      VARCHAR(100) NOT NULL,
    loga_sakums  DATETIME     NOT NULL,
    skaititajs   INT UNSIGNED NOT NULL DEFAULT 0,
    PRIMARY KEY (atslega),
    KEY ix_pieprasijumu_limiti_loga_sakums (loga_sakums)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =====================================================================
-- Sākotnējie dati
-- =====================================================================
INSERT INTO konfiguracija (atslega, vertiba, apraksts) VALUES
  ('limits_pieslegsanas',        '10/60',   'P1.2: pieslēgšanās pieprasījumi no IP (skaits/sekundes; 0 atspējo)'),
  ('limits_registracija',        '5/3600',  'P1.1: reģistrācijas pieprasījumi no IP'),
  ('limits_atjaunosana_ip',      '3/3600',  'P1.5: paroles atjaunošana no IP'),
  ('limits_atjaunosana_epasts',  '3/3600',  'P1.5: paroles atjaunošana pēc e-pasta SHA-256'),
  ('limits_visparejais',         '120/60',  'Pārējie pieprasījumi no IP'),
  ('limits_nederigs_paraksts',   '20/60',   'P5.2, P6.2: pieprasījumi ar nederīgu HMAC parakstu'),
  ('apmaksas_termins_h',         '24',      'P5.2: neapmaksātu pasūtījumu automātiskās atcelšanas termiņš (h)'),
  ('lapas_izmers',               '20',      'P2.1: preču skaits vienā lapā'),
  ('pvn_likmes',                 '0,12,21', 'P7.1: atļautās PVN likmes (%)');

INSERT INTO piegadataji (id, nosaukums, api_adrese) VALUES
  (1, 'Demonstrācijas piegādātājs', 'http://imitacija:8001');

INSERT INTO piegades_veidi (nosaukums, izmaksas, aktivs, piegadataja_id) VALUES
  ('Kurjers',       5.99, 1, 1),
  ('Pakomāts',      2.99, 1, 1),
  ('Pasta nodaļa',  3.49, 1, 1);

-- =====================================================================
-- Lietotnes DB lietotāja tiesības (PPA 2.3.3.): tikai DML, bez DDL
-- =====================================================================
REVOKE ALL PRIVILEGES ON lietotne.* FROM 'lietotne'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON lietotne.* TO 'lietotne'@'%';
FLUSH PRIVILEGES;
