import sqlite3
import os

# Connect to a local SQLite database file (creates it if it doesn't exist)
DB_PATH = 't1d_sensor_data.db'

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    print(f"Connected to database: {DB_PATH}")

    # SQL Schema (Adapted for SQLite from the PostgreSQL schema)
    schema = """
    -- 1. Patients
    CREATE TABLE IF NOT EXISTS patients (
        patient_id TEXT PRIMARY KEY, -- UUID stored as TEXT in SQLite
        clinic_mrn TEXT UNIQUE NOT NULL,
        dob DATE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- 2. Devices
    CREATE TABLE IF NOT EXISTS devices (
        device_id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id TEXT,
        device_type TEXT CHECK(device_type IN ('CGM', 'Pump', 'SmartPen', 'Wearable')),
        manufacturer TEXT,
        model TEXT,
        serial_number TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(patient_id) REFERENCES patients(patient_id)
    );

    -- 3. Glucose Readings
    CREATE TABLE IF NOT EXISTS cgm_readings (
        reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id TEXT,
        device_id INTEGER,
        timestamp_utc TIMESTAMP NOT NULL,
        glucose_value INTEGER NOT NULL,
        trend_arrow TEXT,
        source_file TEXT,
        FOREIGN KEY(patient_id) REFERENCES patients(patient_id),
        FOREIGN KEY(device_id) REFERENCES devices(device_id),
        UNIQUE(patient_id, device_id, timestamp_utc)
    );

    -- 4. Insulin Entries
    CREATE TABLE IF NOT EXISTS insulin_entries (
        entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id TEXT,
        timestamp_utc TIMESTAMP NOT NULL,
        dose_type TEXT CHECK(dose_type IN ('Basal', 'Bolus', 'TempBasal')),
        amount_units REAL NOT NULL,
        duration_minutes INTEGER,
        device_id INTEGER,
        FOREIGN KEY(patient_id) REFERENCES patients(patient_id),
        FOREIGN KEY(device_id) REFERENCES devices(device_id)
    );

    -- 5. Nutrition & Events
    CREATE TABLE IF NOT EXISTS nutrition_events (
        event_id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id TEXT,
        timestamp_utc TIMESTAMP NOT NULL,
        carbs_grams INTEGER,
        activity_type TEXT,
        notes TEXT,
        simulation_run_id INTEGER,
        FOREIGN KEY(patient_id) REFERENCES patients(patient_id),
        FOREIGN KEY(simulation_run_id) REFERENCES simulation_runs(run_id)
    );

    -- 6. Biometrics (Wearables)
    CREATE TABLE IF NOT EXISTS biometrics (
        bio_id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id TEXT,
        timestamp_utc TIMESTAMP NOT NULL,
        metric_type TEXT CHECK(metric_type IN ('HeartRate', 'Steps', 'Sleep', 'HRV')),
        value REAL,
        source_device TEXT,
        FOREIGN KEY(patient_id) REFERENCES patients(patient_id)
    );

    -- 7. Control Logs (Algorithm Decisions)
    CREATE TABLE IF NOT EXISTS control_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id TEXT,
        timestamp_utc TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        algorithm_version TEXT,
        input_state TEXT, -- JSON stored as TEXT
        recommended_action TEXT, -- JSON stored as TEXT
        executed BOOLEAN DEFAULT 0,
        simulation_run_id INTEGER,
        FOREIGN KEY(patient_id) REFERENCES patients(patient_id),
        FOREIGN KEY(simulation_run_id) REFERENCES simulation_runs(run_id)
    );

    -- =====================================================================
    -- Clinical Dataset Tables (UCI Diabetes 130-US Hospitals)
    -- =====================================================================

    -- 8. Patient Demographics (from clinical dataset)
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

    -- 9. Hospital Encounters (from clinical dataset)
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

    -- 10. Encounter Medications (normalized from 23 medication columns)
    CREATE TABLE IF NOT EXISTS encounter_medications (
        med_id INTEGER PRIMARY KEY AUTOINCREMENT,
        encounter_id INTEGER NOT NULL,
        medication_name TEXT NOT NULL,
        status TEXT CHECK(status IN ('No', 'Steady', 'Up', 'Down')),
        FOREIGN KEY(encounter_id) REFERENCES hospital_encounters(encounter_id)
    );

    -- Indexes for Clinical Dataset
    CREATE INDEX IF NOT EXISTS idx_encounters_patient ON hospital_encounters(patient_nbr);
    CREATE INDEX IF NOT EXISTS idx_encounters_readmit ON hospital_encounters(readmitted);
    CREATE INDEX IF NOT EXISTS idx_meds_encounter ON encounter_medications(encounter_id);

    -- =====================================================================
    -- Simulation Tables (UVA/Padova Virtual Patient Model)
    -- =====================================================================

    -- 11. Virtual Patients (UVA/Padova parameters)
    CREATE TABLE IF NOT EXISTS virtual_patients (
        vp_id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id TEXT,
        label TEXT NOT NULL,                    -- e.g. 'Adult_01', 'Child_03'
        body_weight_kg REAL NOT NULL,
        insulin_sensitivity REAL NOT NULL,      -- ISF: mg/dL per unit
        carb_ratio REAL NOT NULL,               -- CR: grams per unit
        basal_rate REAL NOT NULL,               -- U/hr
        target_glucose INTEGER DEFAULT 110,     -- mg/dL
        k1 REAL DEFAULT 0.065,                  -- glucose absorption rate
        k2 REAL DEFAULT 0.079,                  -- glucose clearance rate
        ki REAL DEFAULT 0.0018,                 -- insulin action rate
        ke REAL DEFAULT 0.138,                  -- insulin elimination rate
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(patient_id) REFERENCES patients(patient_id)
    );

    -- 12. Simulation Runs (metadata for each simulation)
    CREATE TABLE IF NOT EXISTS simulation_runs (
        run_id INTEGER PRIMARY KEY AUTOINCREMENT,
        vp_id INTEGER NOT NULL,
        start_time TIMESTAMP NOT NULL,
        end_time TIMESTAMP NOT NULL,
        duration_hours REAL NOT NULL,
        dt_minutes REAL DEFAULT 1.0,            -- simulation timestep
        cgm_sample_minutes REAL DEFAULT 5.0,    -- CGM output interval
        scenario TEXT,                          -- JSON: meal plan, exercise, etc.
        controller_type TEXT DEFAULT 'open_loop', -- 'open_loop', 'PID', 'ML'
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(vp_id) REFERENCES virtual_patients(vp_id)
    );

    -- Indexes for Simulation
    CREATE INDEX IF NOT EXISTS idx_sim_runs_vp ON simulation_runs(vp_id);
    CREATE INDEX IF NOT EXISTS idx_nutrition_sim ON nutrition_events(simulation_run_id);
    """
    
    try:
        cursor.executescript(schema)
        print("Database schema initialized successfully.")
    except sqlite3.Error as e:
        print(f"An error occurred: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    init_db()
