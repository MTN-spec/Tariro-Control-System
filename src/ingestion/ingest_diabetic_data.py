"""
ingest_diabetic_data.py
=======================
Loads the UCI Diabetes 130-US Hospitals dataset (diabetic_data.csv) into the
Tariro T1D Study Database, populating three normalized tables:
  - patient_demographics
  - hospital_encounters
  - encounter_medications

Usage:
    cd <project_root>
    py src/ingestion/ingest_diabetic_data.py
"""

import sqlite3
import csv
import os
import sys
import time

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DB_PATH = os.path.join(PROJECT_ROOT, "t1d_study_database.db")
CSV_PATH = os.path.join(PROJECT_ROOT, "DATASETS", "diabetic_data.csv")

# The 23 medication columns in the CSV (columns 22-44)
MEDICATION_COLUMNS = [
    "metformin", "repaglinide", "nateglinide", "chlorpropamide",
    "glimepiride", "acetohexamide", "glipizide", "glyburide",
    "tolbutamide", "pioglitazone", "rosiglitazone", "acarbose",
    "miglitol", "troglitazone", "tolazamide", "examide",
    "citoglipton", "insulin", "glyburide-metformin",
    "glipizide-metformin", "glimepiride-pioglitazone",
    "metformin-rosiglitazone", "metformin-pioglitazone",
]

# ---------------------------------------------------------------------------
# Schema creation (idempotent)
# ---------------------------------------------------------------------------
CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS patient_demographics (
    demo_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_nbr INTEGER UNIQUE NOT NULL,
    patient_id TEXT,
    race TEXT,
    gender TEXT,
    age_range TEXT,
    weight TEXT,
    FOREIGN KEY(patient_id) REFERENCES patients(patient_id)
);

CREATE TABLE IF NOT EXISTS hospital_encounters (
    encounter_id INTEGER PRIMARY KEY,
    patient_nbr INTEGER NOT NULL,
    admission_type_id INTEGER,
    discharge_disposition_id INTEGER,
    admission_source_id INTEGER,
    time_in_hospital INTEGER,
    num_lab_procedures INTEGER,
    num_procedures INTEGER,
    num_medications INTEGER,
    number_outpatient INTEGER,
    number_emergency INTEGER,
    number_inpatient INTEGER,
    diag_1 TEXT,
    diag_2 TEXT,
    diag_3 TEXT,
    number_diagnoses INTEGER,
    max_glu_serum TEXT,
    a1c_result TEXT,
    change TEXT,
    diabetes_med TEXT,
    readmitted TEXT,
    FOREIGN KEY(patient_nbr) REFERENCES patient_demographics(patient_nbr)
);

CREATE TABLE IF NOT EXISTS encounter_medications (
    med_id INTEGER PRIMARY KEY AUTOINCREMENT,
    encounter_id INTEGER NOT NULL,
    medication_name TEXT NOT NULL,
    status TEXT CHECK(status IN ('No', 'Steady', 'Up', 'Down')),
    FOREIGN KEY(encounter_id) REFERENCES hospital_encounters(encounter_id)
);

CREATE INDEX IF NOT EXISTS idx_encounters_patient ON hospital_encounters(patient_nbr);
CREATE INDEX IF NOT EXISTS idx_encounters_readmit ON hospital_encounters(readmitted);
CREATE INDEX IF NOT EXISTS idx_meds_encounter ON encounter_medications(encounter_id);
"""


def clean(value: str):
    """Replace CSV '?' placeholders with None."""
    return None if value == "?" else value


def int_or_none(value: str):
    """Convert to int, returning None for non-numeric values."""
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def main():
    # -----------------------------------------------------------------------
    # Validate paths
    # -----------------------------------------------------------------------
    if not os.path.isfile(CSV_PATH):
        print(f"ERROR: CSV not found at {CSV_PATH}")
        sys.exit(1)
    if not os.path.isfile(DB_PATH):
        print(f"ERROR: Database not found at {DB_PATH}")
        sys.exit(1)

    print(f"Database : {DB_PATH}")
    print(f"CSV      : {CSV_PATH}")
    print("-" * 60)

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    cursor = conn.cursor()

    # Create tables if they don't already exist
    cursor.executescript(CREATE_TABLES_SQL)
    conn.commit()
    print("[OK] Tables created / verified.")

    # -----------------------------------------------------------------------
    # Read CSV and ingest
    # -----------------------------------------------------------------------
    start = time.time()
    patients_seen = set()   # track unique patient_nbr values
    encounter_count = 0
    medication_count = 0
    skipped_encounters = 0

    with open(CSV_PATH, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        # Batch inserts for performance
        demo_batch = []
        enc_batch = []
        med_batch = []
        BATCH_SIZE = 5000

        for row in reader:
            patient_nbr = int(row["patient_nbr"])
            encounter_id = int(row["encounter_id"])

            # --- Patient Demographics (deduplicated) ---
            if patient_nbr not in patients_seen:
                patients_seen.add(patient_nbr)
                demo_batch.append((
                    patient_nbr,
                    clean(row["race"]),
                    clean(row["gender"]),
                    clean(row["age"]),
                    clean(row["weight"]),
                ))

            # --- Hospital Encounter ---
            enc_batch.append((
                encounter_id,
                patient_nbr,
                int_or_none(row["admission_type_id"]),
                int_or_none(row["discharge_disposition_id"]),
                int_or_none(row["admission_source_id"]),
                int_or_none(row["time_in_hospital"]),
                int_or_none(row["num_lab_procedures"]),
                int_or_none(row["num_procedures"]),
                int_or_none(row["num_medications"]),
                int_or_none(row["number_outpatient"]),
                int_or_none(row["number_emergency"]),
                int_or_none(row["number_inpatient"]),
                clean(row["diag_1"]),
                clean(row["diag_2"]),
                clean(row["diag_3"]),
                int_or_none(row["number_diagnoses"]),
                clean(row["max_glu_serum"]),
                clean(row["A1Cresult"]),
                clean(row["change"]),
                clean(row["diabetesMed"]),
                clean(row["readmitted"]),
            ))
            encounter_count += 1

            # --- Encounter Medications (only non-"No" statuses) ---
            for med_col in MEDICATION_COLUMNS:
                status = clean(row.get(med_col))
                if status and status != "No":
                    med_batch.append((encounter_id, med_col, status))
                    medication_count += 1

            # --- Flush batches ---
            if len(enc_batch) >= BATCH_SIZE:
                _flush(cursor, demo_batch, enc_batch, med_batch)
                demo_batch.clear()
                enc_batch.clear()
                med_batch.clear()
                if encounter_count % 20000 == 0:
                    print(f"  ... processed {encounter_count:,} encounters")

        # Flush remaining
        _flush(cursor, demo_batch, enc_batch, med_batch)

    conn.commit()
    elapsed = time.time() - start

    # -----------------------------------------------------------------------
    # Verification Report
    # -----------------------------------------------------------------------
    print("\n" + "=" * 60)
    print("  INGESTION COMPLETE")
    print("=" * 60)
    print(f"  Time elapsed      : {elapsed:.1f}s")

    # Row counts
    for table in ["patient_demographics", "hospital_encounters", "encounter_medications"]:
        count = cursor.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table:30s}: {count:>10,} rows")

    # Readmission distribution
    print("\n  Readmission Distribution:")
    for row in cursor.execute(
        "SELECT readmitted, COUNT(*) AS n FROM hospital_encounters GROUP BY readmitted ORDER BY n DESC"
    ):
        print(f"    {str(row[0]):>6s} : {row[1]:>10,}")

    # Top medications
    print("\n  Top 5 Active Medications (non-'No'):")
    for row in cursor.execute(
        "SELECT medication_name, COUNT(*) AS n FROM encounter_medications "
        "GROUP BY medication_name ORDER BY n DESC LIMIT 5"
    ):
        print(f"    {row[0]:>30s} : {row[1]:>10,}")

    # Confirm existing tables untouched
    print("\n  Existing tables (untouched):")
    for table in ["patients", "devices", "cgm_readings", "insulin_entries", "control_logs"]:
        try:
            count = cursor.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"    {table:30s}: {count:>10,} rows")
        except sqlite3.OperationalError:
            print(f"    {table:30s}: (does not exist)")

    conn.close()
    print("\n[DONE] Database closed.")


def _flush(cursor, demo_batch, enc_batch, med_batch):
    """Insert batched rows into the database."""
    if demo_batch:
        cursor.executemany(
            "INSERT OR IGNORE INTO patient_demographics "
            "(patient_nbr, race, gender, age_range, weight) VALUES (?, ?, ?, ?, ?)",
            demo_batch,
        )
    if enc_batch:
        cursor.executemany(
            "INSERT OR IGNORE INTO hospital_encounters "
            "(encounter_id, patient_nbr, admission_type_id, "
            "discharge_disposition_id, admission_source_id, "
            "time_in_hospital, num_lab_procedures, num_procedures, "
            "num_medications, number_outpatient, number_emergency, "
            "number_inpatient, diag_1, diag_2, diag_3, number_diagnoses, "
            "max_glu_serum, a1c_result, change, diabetes_med, readmitted) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            enc_batch,
        )
    if med_batch:
        cursor.executemany(
            "INSERT INTO encounter_medications "
            "(encounter_id, medication_name, status) VALUES (?, ?, ?)",
            med_batch,
        )


if __name__ == "__main__":
    main()
