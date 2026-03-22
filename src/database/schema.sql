-- T1D Sensor Database Schema (PostgreSQL Compatible)

-- 1. Patients Table
CREATE TABLE IF NOT EXISTS patients (
    patient_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clinic_mrn TEXT UNIQUE NOT NULL, -- Encrypted MRN
    dob DATE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- 2. Devices Table
CREATE TABLE IF NOT EXISTS devices (
    device_id SERIAL PRIMARY KEY,
    patient_id UUID REFERENCES patients(patient_id) ON DELETE CASCADE,
    device_type VARCHAR(50) NOT NULL CHECK (device_type IN ('CGM', 'Pump', 'SmartPen', 'Wearable')),
    manufacturer VARCHAR(100),
    model VARCHAR(100),
    serial_number VARCHAR(255),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- 3. Glucose Readings (CGM)
CREATE TABLE IF NOT EXISTS cgm_readings (
    reading_id BIGSERIAL PRIMARY KEY,
    patient_id UUID REFERENCES patients(patient_id) ON DELETE CASCADE,
    device_id INTEGER REFERENCES devices(device_id),
    timestamp_utc TIMESTAMP WITH TIME ZONE NOT NULL,
    glucose_value INTEGER NOT NULL, -- Stored in mg/dL
    trend_arrow VARCHAR(50),
    source_file VARCHAR(255), -- To track which CSV it came from
    simulation_run_id INTEGER REFERENCES simulation_runs(run_id),
    UNIQUE(patient_id, device_id, timestamp_utc) -- Prevent duplicates
);

-- 4. Insulin Entries (Pumps/Pens)
CREATE TABLE IF NOT EXISTS insulin_entries (
    entry_id BIGSERIAL PRIMARY KEY,
    patient_id UUID REFERENCES patients(patient_id) ON DELETE CASCADE,
    timestamp_utc TIMESTAMP WITH TIME ZONE NOT NULL,
    dose_type VARCHAR(50) CHECK (dose_type IN ('Basal', 'Bolus', 'TempBasal')),
    amount_units DECIMAL(5, 2) NOT NULL,
    duration_minutes INTEGER, -- For extended bolus or temp basal
    device_id INTEGER REFERENCES devices(device_id)
);

-- 5. Nutrition & Events
CREATE TABLE IF NOT EXISTS nutrition_events (
    event_id BIGSERIAL PRIMARY KEY,
    patient_id UUID REFERENCES patients(patient_id) ON DELETE CASCADE,
    timestamp_utc TIMESTAMP WITH TIME ZONE NOT NULL,
    carbs_grams INTEGER,
    activity_type VARCHAR(100),
    notes TEXT,
    simulation_run_id INTEGER REFERENCES simulation_runs(run_id)
);

-- 6. Biometrics (Wearables - Expanded Scope)
CREATE TABLE IF NOT EXISTS biometrics (
    bio_id BIGSERIAL PRIMARY KEY,
    patient_id UUID REFERENCES patients(patient_id) ON DELETE CASCADE,
    timestamp_utc TIMESTAMP WITH TIME ZONE NOT NULL,
    metric_type VARCHAR(50) CHECK (metric_type IN ('HeartRate', 'Steps', 'Sleep', 'HRV')),
    value DECIMAL(10, 2),
    source_device VARCHAR(100)
);

-- 7. Control Logs (Algorithm Decisions)
CREATE TABLE IF NOT EXISTS control_logs (
    log_id BIGSERIAL PRIMARY KEY,
    patient_id UUID REFERENCES patients(patient_id) ON DELETE CASCADE,
    timestamp_utc TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    algorithm_version VARCHAR(50),
    input_state JSONB, -- Snapshot of Glucose/IOB/Carbs
    recommended_action JSONB, -- e.g. {"new_basal": 1.2}
    executed BOOLEAN DEFAULT FALSE
);

-- Indexes for Performance
CREATE INDEX idx_cgm_time ON cgm_readings(timestamp_utc);
CREATE INDEX idx_insulin_time ON insulin_entries(timestamp_utc);
CREATE INDEX idx_control_time ON control_logs(timestamp_utc);

-- =========================================================================
-- Simulation Tables (UVA/Padova Virtual Patient Model)
-- =========================================================================

-- 11. Virtual Patients (UVA/Padova parameters)
CREATE TABLE IF NOT EXISTS virtual_patients (
    vp_id SERIAL PRIMARY KEY,
    patient_id UUID REFERENCES patients(patient_id),
    label VARCHAR(50) NOT NULL,
    body_weight_kg DECIMAL(5,1) NOT NULL,
    insulin_sensitivity DECIMAL(6,2) NOT NULL,
    carb_ratio DECIMAL(5,2) NOT NULL,
    basal_rate DECIMAL(4,2) NOT NULL,
    target_glucose INTEGER DEFAULT 110,
    k1 DECIMAL(6,4) DEFAULT 0.065,
    k2 DECIMAL(6,4) DEFAULT 0.079,
    ki DECIMAL(6,4) DEFAULT 0.0018,
    ke DECIMAL(6,4) DEFAULT 0.138,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- 12. Simulation Runs
CREATE TABLE IF NOT EXISTS simulation_runs (
    run_id SERIAL PRIMARY KEY,
    vp_id INTEGER REFERENCES virtual_patients(vp_id),
    start_time TIMESTAMP WITH TIME ZONE NOT NULL,
    end_time TIMESTAMP WITH TIME ZONE NOT NULL,
    duration_hours DECIMAL(8,2) NOT NULL,
    dt_minutes DECIMAL(4,1) DEFAULT 1.0,
    cgm_sample_minutes DECIMAL(4,1) DEFAULT 5.0,
    scenario JSONB,
    controller_type VARCHAR(20) DEFAULT 'open_loop',
    notes TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_sim_runs_vp ON simulation_runs(vp_id);
CREATE INDEX idx_nutrition_sim ON nutrition_events(simulation_run_id);

-- =========================================================================
-- Clinical Dataset Tables (UCI Diabetes 130-US Hospitals)
-- =========================================================================

-- 8. Patient Demographics (from clinical dataset)
CREATE TABLE IF NOT EXISTS patient_demographics (
    demo_id BIGSERIAL PRIMARY KEY,
    patient_nbr INTEGER UNIQUE NOT NULL,         -- Original patient ID from CSV
    patient_id UUID REFERENCES patients(patient_id), -- Optional FK to existing patients
    race VARCHAR(50),
    gender VARCHAR(20),
    age_range VARCHAR(20),                       -- e.g. '[50-60)'
    weight VARCHAR(20)
);

-- 9. Hospital Encounters (from clinical dataset)
CREATE TABLE IF NOT EXISTS hospital_encounters (
    encounter_id INTEGER PRIMARY KEY,            -- From CSV
    patient_nbr INTEGER NOT NULL REFERENCES patient_demographics(patient_nbr),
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
    max_glu_serum VARCHAR(20),                   -- Lab result category
    a1c_result VARCHAR(20),                      -- HbA1c result category
    change VARCHAR(10),                          -- Medication change flag
    diabetes_med VARCHAR(10),                    -- On diabetes medication
    readmitted VARCHAR(10)                       -- Target: NO, >30, <30
);

-- 10. Encounter Medications (normalized from 23 medication columns)
CREATE TABLE IF NOT EXISTS encounter_medications (
    med_id BIGSERIAL PRIMARY KEY,
    encounter_id INTEGER NOT NULL REFERENCES hospital_encounters(encounter_id),
    medication_name VARCHAR(100) NOT NULL,
    status VARCHAR(10) CHECK(status IN ('No', 'Steady', 'Up', 'Down'))
);

-- Indexes for Clinical Dataset
CREATE INDEX idx_encounters_patient ON hospital_encounters(patient_nbr);
CREATE INDEX idx_encounters_readmit ON hospital_encounters(readmitted);
CREATE INDEX idx_meds_encounter ON encounter_medications(encounter_id);
