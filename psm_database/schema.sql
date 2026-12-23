-- =====================================================================
-- PSM Similarity Analysis System - SQLite schema (seven tables)
-- Based on the ERD dated 2 December 2026, plus the PENSYARAH table and the
-- 'Pensyarah' role added on 23 December 2026 (supervisor review).
-- An existing six-table psm.db is upgraded with:
--     python scripts/migrate_add_pensyarah.py
-- Safe to run more than once: every statement uses IF NOT EXISTS and
-- nothing in this file ever drops or deletes data.
-- =====================================================================

-- ---------------------------------------------------------------------
-- TABLE 1: AKAUN_PENGGUNA  (common account data for Pelajar, Pensyarah and Pentadbir)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS AKAUN_PENGGUNA (
    ID_AKAUN          INTEGER PRIMARY KEY AUTOINCREMENT,
    NAMA_PENGGUNA     TEXT NOT NULL CHECK (length(trim(NAMA_PENGGUNA)) > 0),
    EMEL              TEXT NOT NULL UNIQUE COLLATE NOCASE
                           CHECK (length(trim(EMEL)) > 0),
    HASH_KATA_LALUAN  TEXT NOT NULL CHECK (length(HASH_KATA_LALUAN) > 0),
    PERANAN           TEXT NOT NULL CHECK (PERANAN IN ('Pelajar', 'Pentadbir', 'Pensyarah'))
);

-- ---------------------------------------------------------------------
-- TABLE 2: PELAJAR  (AKAUN_PENGGUNA 1 : 0..1 PELAJAR)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS PELAJAR (
    ID_PELAJAR  INTEGER PRIMARY KEY AUTOINCREMENT,
    ID_AKAUN    INTEGER NOT NULL UNIQUE,
    NO_MATRIK   TEXT NOT NULL UNIQUE CHECK (length(trim(NO_MATRIK)) > 0),
    FOREIGN KEY (ID_AKAUN) REFERENCES AKAUN_PENGGUNA (ID_AKAUN)
        ON UPDATE CASCADE ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- TABLE 3: PENTADBIR  (AKAUN_PENGGUNA 1 : 0..1 PENTADBIR)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS PENTADBIR (
    ID_PENTADBIR  INTEGER PRIMARY KEY AUTOINCREMENT,
    ID_AKAUN      INTEGER NOT NULL UNIQUE,
    NO_STAF       TEXT NOT NULL UNIQUE CHECK (length(trim(NO_STAF)) > 0),
    FOREIGN KEY (ID_AKAUN) REFERENCES AKAUN_PENGGUNA (ID_AKAUN)
        ON UPDATE CASCADE ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- TABLE 7: PENSYARAH  (AKAUN_PENGGUNA 1 : 0..1 PENSYARAH)
-- Lecturers register themselves with their staff number. They can read the
-- archive and search titles; they are not linked to REKOD_PSM.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS PENSYARAH (
    ID_PENSYARAH  INTEGER PRIMARY KEY AUTOINCREMENT,
    ID_AKAUN      INTEGER NOT NULL UNIQUE,
    NO_STAF       TEXT NOT NULL UNIQUE CHECK (length(trim(NO_STAF)) > 0),
    FOREIGN KEY (ID_AKAUN) REFERENCES AKAUN_PENGGUNA (ID_AKAUN)
        ON UPDATE CASCADE ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- TABLE 4: KATEGORI  (the four official JSK project categories)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS KATEGORI (
    ID_KATEGORI         INTEGER PRIMARY KEY AUTOINCREMENT,
    NAMA_KATEGORI       TEXT NOT NULL CHECK (length(trim(NAMA_KATEGORI)) > 0),
    DESKRIPSI_KATEGORI  TEXT
);

-- ---------------------------------------------------------------------
-- TABLE 5: TAJUK  (the actual historical PSM project titles)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS TAJUK (
    ID_TAJUK  INTEGER PRIMARY KEY AUTOINCREMENT,
    TAJUK     TEXT NOT NULL CHECK (length(trim(TAJUK)) > 0)
);

-- ---------------------------------------------------------------------
-- TABLE 6: REKOD_PSM  (historical PSM archive record)
--   PENTADBIR 1 : 0..N REKOD_PSM
--   KATEGORI  1 : 0..N REKOD_PSM
--   TAJUK     1 : 1    REKOD_PSM   (ID_TAJUK is UNIQUE, not the primary key)
-- All three foreign keys use RESTRICT so that deleting an administrator,
-- category or title can never silently delete archive records.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS REKOD_PSM (
    ID_REKOD_PSM  INTEGER PRIMARY KEY AUTOINCREMENT,
    ID_PENTADBIR  INTEGER NOT NULL,
    ID_KATEGORI   INTEGER NOT NULL,
    ID_TAJUK      INTEGER NOT NULL UNIQUE,
    ABSTRAK_BM    TEXT,
    ABSTRAK_BI    TEXT,
    TAHUN         INTEGER CHECK (TAHUN IS NULL OR TAHUN BETWEEN 1900 AND 2100),
    FOREIGN KEY (ID_PENTADBIR) REFERENCES PENTADBIR (ID_PENTADBIR)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    FOREIGN KEY (ID_KATEGORI)  REFERENCES KATEGORI (ID_KATEGORI)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    FOREIGN KEY (ID_TAJUK)     REFERENCES TAJUK (ID_TAJUK)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

-- Indexes (speed only; they do not change the ERD)
CREATE INDEX IF NOT EXISTS IDX_REKOD_PSM_KATEGORI  ON REKOD_PSM (ID_KATEGORI);
CREATE INDEX IF NOT EXISTS IDX_REKOD_PSM_PENTADBIR ON REKOD_PSM (ID_PENTADBIR);
CREATE INDEX IF NOT EXISTS IDX_REKOD_PSM_TAHUN     ON REKOD_PSM (TAHUN);

-- ---------------------------------------------------------------------
-- Triggers that enforce the XOR rule (one account = exactly one profile)
-- and protect administrator authorisation.
-- ---------------------------------------------------------------------

-- Each profile may only be attached to an account with the matching role
-- that has no other profile (Pelajar XOR Pentadbir XOR Pensyarah).
CREATE TRIGGER IF NOT EXISTS TRG_PELAJAR_XOR_INSERT
BEFORE INSERT ON PELAJAR
BEGIN
    SELECT RAISE(ABORT, 'XOR: akaun mesti berperanan Pelajar dan tidak boleh mempunyai profil lain')
    WHERE NOT EXISTS (SELECT 1 FROM AKAUN_PENGGUNA
                      WHERE ID_AKAUN = NEW.ID_AKAUN AND PERANAN = 'Pelajar')
       OR EXISTS (SELECT 1 FROM PENTADBIR WHERE ID_AKAUN = NEW.ID_AKAUN)
       OR EXISTS (SELECT 1 FROM PENSYARAH WHERE ID_AKAUN = NEW.ID_AKAUN);
END;

CREATE TRIGGER IF NOT EXISTS TRG_PELAJAR_XOR_UPDATE
BEFORE UPDATE OF ID_AKAUN ON PELAJAR
BEGIN
    SELECT RAISE(ABORT, 'XOR: akaun mesti berperanan Pelajar dan tidak boleh mempunyai profil lain')
    WHERE NOT EXISTS (SELECT 1 FROM AKAUN_PENGGUNA
                      WHERE ID_AKAUN = NEW.ID_AKAUN AND PERANAN = 'Pelajar')
       OR EXISTS (SELECT 1 FROM PENTADBIR WHERE ID_AKAUN = NEW.ID_AKAUN)
       OR EXISTS (SELECT 1 FROM PENSYARAH WHERE ID_AKAUN = NEW.ID_AKAUN);
END;

CREATE TRIGGER IF NOT EXISTS TRG_PENTADBIR_XOR_INSERT
BEFORE INSERT ON PENTADBIR
BEGIN
    SELECT RAISE(ABORT, 'XOR: akaun mesti berperanan Pentadbir dan tidak boleh mempunyai profil lain')
    WHERE NOT EXISTS (SELECT 1 FROM AKAUN_PENGGUNA
                      WHERE ID_AKAUN = NEW.ID_AKAUN AND PERANAN = 'Pentadbir')
       OR EXISTS (SELECT 1 FROM PELAJAR WHERE ID_AKAUN = NEW.ID_AKAUN)
       OR EXISTS (SELECT 1 FROM PENSYARAH WHERE ID_AKAUN = NEW.ID_AKAUN);
END;

CREATE TRIGGER IF NOT EXISTS TRG_PENTADBIR_XOR_UPDATE
BEFORE UPDATE OF ID_AKAUN ON PENTADBIR
BEGIN
    SELECT RAISE(ABORT, 'XOR: akaun mesti berperanan Pentadbir dan tidak boleh mempunyai profil lain')
    WHERE NOT EXISTS (SELECT 1 FROM AKAUN_PENGGUNA
                      WHERE ID_AKAUN = NEW.ID_AKAUN AND PERANAN = 'Pentadbir')
       OR EXISTS (SELECT 1 FROM PELAJAR WHERE ID_AKAUN = NEW.ID_AKAUN)
       OR EXISTS (SELECT 1 FROM PENSYARAH WHERE ID_AKAUN = NEW.ID_AKAUN);
END;

CREATE TRIGGER IF NOT EXISTS TRG_PENSYARAH_XOR_INSERT
BEFORE INSERT ON PENSYARAH
BEGIN
    SELECT RAISE(ABORT, 'XOR: akaun mesti berperanan Pensyarah dan tidak boleh mempunyai profil lain')
    WHERE NOT EXISTS (SELECT 1 FROM AKAUN_PENGGUNA
                      WHERE ID_AKAUN = NEW.ID_AKAUN AND PERANAN = 'Pensyarah')
       OR EXISTS (SELECT 1 FROM PELAJAR WHERE ID_AKAUN = NEW.ID_AKAUN)
       OR EXISTS (SELECT 1 FROM PENTADBIR WHERE ID_AKAUN = NEW.ID_AKAUN);
END;

CREATE TRIGGER IF NOT EXISTS TRG_PENSYARAH_XOR_UPDATE
BEFORE UPDATE OF ID_AKAUN ON PENSYARAH
BEGIN
    SELECT RAISE(ABORT, 'XOR: akaun mesti berperanan Pensyarah dan tidak boleh mempunyai profil lain')
    WHERE NOT EXISTS (SELECT 1 FROM AKAUN_PENGGUNA
                      WHERE ID_AKAUN = NEW.ID_AKAUN AND PERANAN = 'Pensyarah')
       OR EXISTS (SELECT 1 FROM PELAJAR WHERE ID_AKAUN = NEW.ID_AKAUN)
       OR EXISTS (SELECT 1 FROM PENTADBIR WHERE ID_AKAUN = NEW.ID_AKAUN);
END;

-- The role of an existing account can never be changed, so nobody can turn
-- a student or lecturer account into an administrator account.
CREATE TRIGGER IF NOT EXISTS TRG_AKAUN_PERANAN_TETAP
BEFORE UPDATE OF PERANAN ON AKAUN_PENGGUNA
WHEN OLD.PERANAN <> NEW.PERANAN
BEGIN
    SELECT RAISE(ABORT, 'PERANAN akaun tidak boleh ditukar selepas akaun dicipta');
END;

-- ---------------------------------------------------------------------
-- Keeps the TAJUK 1:1 REKOD_PSM relationship intact: when an archive record
-- is deleted, its title row is removed too, so no orphan title remains.
-- ---------------------------------------------------------------------
CREATE TRIGGER IF NOT EXISTS TRG_REKOD_PSM_PADAM_TAJUK
AFTER DELETE ON REKOD_PSM
BEGIN
    DELETE FROM TAJUK WHERE ID_TAJUK = OLD.ID_TAJUK;
END;
