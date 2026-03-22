import sqlite3
import os
from datetime import datetime

# --- Configuration ---
DB_NAME = "t1d_study_database.db"
DB_PATH = os.path.join(os.getcwd(), DB_NAME)

print(f"--- STEP 1: INITIALIZING DATABASE AT {DB_PATH} ---")

# Connect (Creates file if not exists)
conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# --- STEP 2: DEFINING THE SCHEMA (TABLES) ---
print("--- STEP 2: CREATING TABLES ---")
# cleanup for fresh run
cursor.executescript("""
DROP TABLE IF EXISTS cgm_readings;
DROP TABLE IF EXISTS insulin_entries;
DROP TABLE IF EXISTS devices;
DROP TABLE IF EXISTS patients;
""")

# 1. Patients
cursor.execute("""
CREATE TABLE patients (
    patient_id TEXT PRIMARY KEY,
    clinic_mrn TEXT UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
""")
print("✔ Table 'patients' created.")

# 2. Devices
cursor.execute("""
CREATE TABLE devices (
    device_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT,
    device_type TEXT,
    manufacturer TEXT,
    serial_number TEXT,
    FOREIGN KEY(patient_id) REFERENCES patients(patient_id)
);
""")
print("✔ Table 'devices' created.")

# 3. CGM Readings
cursor.execute("""
CREATE TABLE cgm_readings (
    reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT,
    timestamp_utc TIMESTAMP,
    glucose_value INTEGER,
    trend_arrow TEXT,
    FOREIGN KEY(patient_id) REFERENCES patients(patient_id)
);
""")
print("✔ Table 'cgm_readings' created.")

# 4. Insulin Entries
cursor.execute("""
CREATE TABLE insulin_entries (
    entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT,
    timestamp_utc TIMESTAMP,
    dose_type TEXT,
    amount_units REAL,
    FOREIGN KEY(patient_id) REFERENCES patients(patient_id)
);
""")
print("✔ Table 'insulin_entries' created.")


# --- STEP 3: INSERTING MOCK DATA ---
print("\n--- STEP 3: LOADING DATA ---")

# Create a Patient
pid = "patient_001"
cursor.execute("INSERT INTO patients (patient_id, clinic_mrn) VALUES (?, ?)", (pid, "MRN-XYZ-123"))
print(f"✔ Patient '{pid}' inserted.")

# Create a Device
cursor.execute("INSERT INTO devices (patient_id, device_type, manufacturer) VALUES (?, ?, ?)", 
               (pid, "CGM", "Dexcom"))
print("✔ Device 'Dexcom' inserted.")

# Insert 5 Readings (Colab-style rapid check)
readings = [
    (pid, "2025-01-01 08:00:00", 120, "Flat"),
    (pid, "2025-01-01 08:05:00", 125, "FortyFiveUp"),
    (pid, "2025-01-01 08:10:00", 132, "FortyFiveUp"),
    (pid, "2025-01-01 08:15:00", 145, "SingleUp"),
    (pid, "2025-01-01 08:20:00", 160, "SingleUp"),
]
cursor.executemany("INSERT INTO cgm_readings (patient_id, timestamp_utc, glucose_value, trend_arrow) VALUES (?, ?, ?, ?)", readings)
print(f"✔ {len(readings)} CGM readings inserted.")

# Insert 1 Insulin Dose
cursor.execute("INSERT INTO insulin_entries (patient_id, timestamp_utc, dose_type, amount_units) VALUES (?, ?, ?, ?)",
               (pid, "2025-01-01 08:12:00", "Bolus", 2.5))
print("✔ 1 Insulin Bolus inserted.")

conn.commit()

# --- STEP 4: VERIFYING/QUERYING ---
print("\n--- STEP 4: VERIFICATION QUERY ---")
print("Querying: 'Show me the glucose trend and any insulin taken for patient_001'")

sql = """
SELECT 
    c.timestamp_utc, 
    c.glucose_value, 
    c.trend_arrow,
    i.amount_units as insulin_units
FROM cgm_readings c
LEFT JOIN insulin_entries i 
    ON c.patient_id = i.patient_id 
    AND i.timestamp_utc BETWEEN datetime(c.timestamp_utc, '-2 minutes') AND datetime(c.timestamp_utc, '+2 minutes')
WHERE c.patient_id = ?
ORDER BY c.timestamp_utc
"""

rows = cursor.execute(sql, (pid,)).fetchall()
print(f"{'Time':<20} | {'Glucose':<8} | {'Trend':<12} | {'Insulin'}")
print("-" * 60)
for r in rows:
    ins = f"{r[3]} u" if r[3] else "-"
    print(f"{r[0]:<20} | {r[1]:<8} | {r[2]:<12} | {ins}")

conn.close()
print("\n--- DONE: Database is functional and ready. ---")
