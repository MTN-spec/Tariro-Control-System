"""
run_simulation.py
=================
Orchestrates UVA/Padova simulation: creates virtual patients, generates meal
plans, runs the glucose-insulin dynamics model, and stores all results in
the Tariro T1D database.

Usage:
    cd <project_root>
    py -m src.simulation.run_simulation --patients 3 --days 7
    py -m src.simulation.run_simulation --patients 10 --days 30 --seed 123
"""

import argparse
import json
import os
import sqlite3
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone

# Allow running as module or script
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.simulation.patient_model import VirtualPatientModel, generate_patient_cohort
from src.simulation.meal_generator import generate_multi_day_plan

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DB_PATH = os.path.join(PROJECT_ROOT, "t1d_study_database.db")

# Schema needed for simulation (idempotent)
ENSURE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS virtual_patients (
    vp_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT,
    label TEXT NOT NULL,
    body_weight_kg REAL NOT NULL,
    insulin_sensitivity REAL NOT NULL,
    carb_ratio REAL NOT NULL,
    basal_rate REAL NOT NULL,
    target_glucose INTEGER DEFAULT 110,
    k1 REAL DEFAULT 0.065,
    k2 REAL DEFAULT 0.079,
    ki REAL DEFAULT 0.0018,
    ke REAL DEFAULT 0.138,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS simulation_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    vp_id INTEGER NOT NULL,
    start_time TIMESTAMP NOT NULL,
    end_time TIMESTAMP NOT NULL,
    duration_hours REAL NOT NULL,
    dt_minutes REAL DEFAULT 1.0,
    cgm_sample_minutes REAL DEFAULT 5.0,
    scenario TEXT,
    controller_type TEXT DEFAULT 'open_loop',
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(vp_id) REFERENCES virtual_patients(vp_id)
);

CREATE TABLE IF NOT EXISTS nutrition_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT,
    timestamp_utc TIMESTAMP NOT NULL,
    carbs_grams INTEGER,
    activity_type TEXT,
    notes TEXT,
    simulation_run_id INTEGER,
    FOREIGN KEY(simulation_run_id) REFERENCES simulation_runs(run_id)
);

CREATE TABLE IF NOT EXISTS biometrics (
    bio_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT,
    timestamp_utc TIMESTAMP NOT NULL,
    metric_type TEXT CHECK(metric_type IN ('HeartRate', 'Steps', 'Sleep', 'HRV')),
    value REAL,
    source_device TEXT
);
"""


def run_simulation(conn: sqlite3.Connection,
                   patient_params: dict,
                   days: int,
                   seed: int,
                   dt: float = 1.0,
                   cgm_interval: float = 5.0,
                   sim_start: datetime = None) -> dict:
    """Run a full simulation for one virtual patient and store results in DB.

    Args:
        conn:           SQLite connection
        patient_params: Dict of patient parameters for VirtualPatientModel
        days:           Number of days to simulate
        seed:           Random seed for meal plan
        dt:             Simulation timestep (minutes)
        cgm_interval:   CGM sampling interval (minutes)
        sim_start:      Simulation start datetime (default: 2025-01-01 00:00 UTC)

    Returns:
        Dict with summary statistics
    """
    cursor = conn.cursor()

    if sim_start is None:
        sim_start = datetime(2025, 1, 1, 0, 0, 0, tzinfo=timezone.utc)

    label = patient_params.get("_label", "Patient")
    total_minutes = days * 1440

    # -----------------------------------------------------------------------
    # 1. Register virtual patient in DB
    # -----------------------------------------------------------------------
    clinic_mrn = f"SIM-{label}"
    
    # Check if patient exists
    row = cursor.execute("SELECT patient_id FROM patients WHERE clinic_mrn = ?", (clinic_mrn,)).fetchone()
    
    if row:
        patient_id = row[0]
    else:
        patient_id = str(uuid.uuid4())
        cursor.execute(
            "INSERT INTO patients (patient_id, clinic_mrn) VALUES (?, ?)",
            (patient_id, clinic_mrn)
        )

    # Always insert a new virtual_patient record for this specific parameter set
    cursor.execute(
        "INSERT INTO virtual_patients "
        "(patient_id, label, body_weight_kg, insulin_sensitivity, carb_ratio, "
        "basal_rate, target_glucose, k1, k2, ki, ke) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (patient_id, label, patient_params["body_weight_kg"],
         patient_params["insulin_sensitivity"], patient_params["carb_ratio"],
         patient_params["basal_rate"], patient_params["target_glucose"],
         patient_params.get("p1", 0.028),    # k1 <-- p1 (glucose effectiveness)
         patient_params.get("p2", 0.025),    # k2 <-- p2 (insulin action onset)
         patient_params.get("p3", 0.000013), # ki <-- p3 (insulin sensitivity)
         1.0/patient_params.get("tau_sc", 55.0)) # ke <-- 1/tau_sc (approx clearance rate proxy)
    )
    vp_id = cursor.lastrowid

    # Register device (simulated CGM) - reuse if exists
    cursor.execute(
        "INSERT OR IGNORE INTO devices (patient_id, device_type, manufacturer) "
        "VALUES (?, 'CGM', 'Simulated (UVA/Padova)')",
        (patient_id,)
    )
    # We don't strictly need device_id for readings in current schema, but good to have
    # Fetch it just in case
    # device_id = cursor.execute("SELECT device_id FROM devices WHERE patient_id=?", (patient_id,)).fetchone()[0]

    # -----------------------------------------------------------------------
    # 2. Generate meal plan
    # -----------------------------------------------------------------------
    meal_plan = generate_multi_day_plan(days, seed=seed)

    # Build a quick lookup: minute → carbs (mg)
    meal_schedule = {}
    for meal in meal_plan:
        t = meal["total_minutes"]
        meal_schedule[t] = meal["carbs_grams"] * 1000  # grams → mg for model

    # -----------------------------------------------------------------------
    # 3. Create simulation run record
    # -----------------------------------------------------------------------
    sim_end = sim_start + timedelta(minutes=total_minutes)
    scenario_json = json.dumps({
        "meals": len(meal_plan),
        "days": days,
        "meal_seed": seed,
    })
    cursor.execute(
        "INSERT INTO simulation_runs "
        "(vp_id, start_time, end_time, duration_hours, dt_minutes, "
        "cgm_sample_minutes, scenario, controller_type, notes) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (vp_id,
         sim_start.isoformat(),
         sim_end.isoformat(),
         days * 24.0,
         dt,
         cgm_interval,
         scenario_json,
         "open_loop",
         f"Simulated {label}, {days} days, seed={seed}")
    )
    run_id = cursor.lastrowid

    # -----------------------------------------------------------------------
    # 4. Store meal events in nutrition_events
    # -----------------------------------------------------------------------
    for meal in meal_plan:
        meal_time = sim_start + timedelta(minutes=meal["total_minutes"])
        cursor.execute(
            "INSERT INTO nutrition_events "
            "(patient_id, timestamp_utc, carbs_grams, activity_type, notes, simulation_run_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (patient_id, meal_time.isoformat(), meal["carbs_grams"],
             "meal", meal["meal_type"], run_id)
        )

    # -----------------------------------------------------------------------
    # 5. Run simulation
    # -----------------------------------------------------------------------
    model = VirtualPatientModel(patient_params)
    basal = patient_params["basal_rate"]

    cgm_batch = []
    insulin_batch = []

    cgm_count = 0
    insulin_count = 0
    glucose_sum = 0.0
    time_in_range = 0
    time_below = 0
    time_above = 0
    total_samples = 0

    for minute in range(total_minutes):
        # Check for meal at this minute
        carbs_mg = meal_schedule.get(minute, 0.0)

        # Simple open-loop: fixed basal, + meal bolus based on carb ratio
        bolus = 0.0
        if carbs_mg > 0:
            carbs_g = carbs_mg / 1000.0
            bolus = carbs_g / patient_params["carb_ratio"]

            # Record bolus
            ts = sim_start + timedelta(minutes=minute)
            insulin_batch.append((
                patient_id, ts.isoformat(), "Bolus", round(bolus, 2)
            ))
            insulin_count += 1

        # Step the model
        model.step(dt, insulin_u_hr=basal, carbs_mg=carbs_mg, bolus_u=bolus)

        # Record CGM at interval
        if minute % int(cgm_interval) == 0:
            ts = sim_start + timedelta(minutes=minute)
            glucose = model.read_cgm()

            cgm_batch.append((
                patient_id, ts.isoformat(), glucose, f"sim_run_{run_id}"
            ))
            cgm_count += 1
            glucose_sum += glucose
            total_samples += 1

            # Clinical metrics
            if glucose < 70:
                time_below += 1
            elif glucose > 180:
                time_above += 1
            else:
                time_in_range += 1

        # Batch insert every 10,000 steps
        if len(cgm_batch) >= 2000:
            _flush_batches(cursor, cgm_batch, insulin_batch)
            cgm_batch.clear()
            insulin_batch.clear()

    # Flush remaining
    _flush_batches(cursor, cgm_batch, insulin_batch)

    # Record basal as one entry per day
    for day in range(days):
        ts = sim_start + timedelta(days=day)
        cursor.execute(
            "INSERT INTO insulin_entries "
            "(patient_id, timestamp_utc, dose_type, amount_units) "
            "VALUES (?, ?, ?, ?)",
            (patient_id, ts.isoformat(), "Basal", round(basal * 24, 2))
        )

    conn.commit()

    # -----------------------------------------------------------------------
    # Summary
    # -----------------------------------------------------------------------
    avg_glucose = glucose_sum / total_samples if total_samples > 0 else 0
    tir = (time_in_range / total_samples * 100) if total_samples > 0 else 0
    tbr = (time_below / total_samples * 100) if total_samples > 0 else 0
    tar = (time_above / total_samples * 100) if total_samples > 0 else 0

    return {
        "label": label,
        "patient_id": patient_id,
        "vp_id": vp_id,
        "run_id": run_id,
        "cgm_readings": cgm_count,
        "insulin_entries": insulin_count + days,  # boluses + daily basal
        "meal_events": len(meal_plan),
        "avg_glucose": round(avg_glucose, 1),
        "TIR_pct": round(tir, 1),
        "TBR_pct": round(tbr, 1),
        "TAR_pct": round(tar, 1),
    }


def _flush_batches(cursor, cgm_batch, insulin_batch):
    """Batch insert CGM and insulin data."""
    if cgm_batch:
        cursor.executemany(
            "INSERT OR IGNORE INTO cgm_readings "
            "(patient_id, timestamp_utc, glucose_value, trend_arrow) "
            "VALUES (?, ?, ?, ?)",
            cgm_batch
        )
    if insulin_batch:
        cursor.executemany(
            "INSERT INTO insulin_entries "
            "(patient_id, timestamp_utc, dose_type, amount_units) "
            "VALUES (?, ?, ?, ?)",
            insulin_batch
        )


def main():
    parser = argparse.ArgumentParser(
        description="Run UVA/Padova T1D simulation and store results in DB"
    )
    parser.add_argument("--patients", type=int, default=3,
                        help="Number of virtual patients (default: 3)")
    parser.add_argument("--days", type=int, default=7,
                        help="Simulation days per patient (default: 7)")
    parser.add_argument("--seed", type=int, default=42,
                        help="Random seed for reproducibility (default: 42)")
    parser.add_argument("--dt", type=float, default=1.0,
                        help="Simulation timestep in minutes (default: 1.0)")
    parser.add_argument("--cgm-interval", type=float, default=5.0,
                        help="CGM sampling interval in minutes (default: 5.0)")
    parser.add_argument("--db", type=str, default=None,
                        help="Database path (default: t1d_study_database.db)")
    args = parser.parse_args()

    db_path = args.db or DB_PATH
    if not os.path.isfile(db_path):
        print(f"ERROR: Database not found at {db_path}")
        sys.exit(1)

    print(f"\n  UVA/Padova T1D Simulation")
    print(f"  ========================")
    print(f"  Patients : {args.patients}")
    print(f"  Days     : {args.days}")
    print(f"  Timestep : {args.dt} min")
    print(f"  CGM rate : every {args.cgm_interval} min")
    print(f"  Seed     : {args.seed}")
    print(f"  Database : {db_path}")
    print()

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.executescript(ENSURE_TABLES_SQL)
    conn.commit()

    # Generate patient cohort
    cohort = generate_patient_cohort(args.patients, seed=args.seed)

    start = time.time()
    results = []

    for i, patient_params in enumerate(cohort):
        label = patient_params["_label"]
        print(f"  [{i+1}/{args.patients}] Simulating {label} "
              f"({args.days} days)...", end=" ", flush=True)

        t0 = time.time()
        result = run_simulation(
            conn, patient_params, args.days,
            seed=args.seed + i,
            dt=args.dt,
            cgm_interval=args.cgm_interval,
        )
        elapsed = time.time() - t0
        print(f"done ({elapsed:.1f}s)")
        results.append(result)

    total_elapsed = time.time() - start

    # -----------------------------------------------------------------------
    # Summary report
    # -----------------------------------------------------------------------
    print(f"\n  {'='*62}")
    print(f"  SIMULATION COMPLETE — {total_elapsed:.1f}s total")
    print(f"  {'='*62}")
    print(f"  {'Patient':<12} {'CGM':>8} {'Insulin':>8} {'Meals':>6} "
          f"{'Avg BG':>7} {'TIR%':>6} {'TBR%':>6} {'TAR%':>6}")
    print(f"  {'-'*62}")

    total_cgm = 0
    total_ins = 0
    total_meals = 0

    for r in results:
        print(f"  {r['label']:<12} {r['cgm_readings']:>8,} {r['insulin_entries']:>8} "
              f"{r['meal_events']:>6} {r['avg_glucose']:>7.1f} "
              f"{r['TIR_pct']:>5.1f}% {r['TBR_pct']:>5.1f}% {r['TAR_pct']:>5.1f}%")
        total_cgm += r["cgm_readings"]
        total_ins += r["insulin_entries"]
        total_meals += r["meal_events"]

    print(f"  {'-'*62}")
    print(f"  {'TOTAL':<12} {total_cgm:>8,} {total_ins:>8} {total_meals:>6}")

    # Verify DB totals
    cursor = conn.cursor()
    for table in ["cgm_readings", "insulin_entries", "nutrition_events",
                   "virtual_patients", "simulation_runs"]:
        count = cursor.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"\n  DB: {table:<25} = {count:>10,} rows")

    conn.close()
    print(f"\n  [DONE] Database closed.\n")


if __name__ == "__main__":
    main()
