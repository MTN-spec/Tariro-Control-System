"""
export_data.py
==============
Exports the simulated dataset to CSV files for sharing and external analysis.
"""

import sqlite3
import pandas as pd
import os
import sys

# Configuration
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DB_PATH = os.path.join(PROJECT_ROOT, "t1d_study_database.db")
EXPORT_DIR = os.path.join(PROJECT_ROOT, "exports")

def export_simulation_data():
    if not os.path.exists(EXPORT_DIR):
        os.makedirs(EXPORT_DIR)
        
    conn = sqlite3.connect(DB_PATH)
    
    print(f"Exporting simulation data to: {EXPORT_DIR}")
    
    # 1. Virtual Patients (Parameters)
    print("  - virtual_patients.csv...", end=" ")
    df_vp = pd.read_sql_query("SELECT * FROM virtual_patients", conn)
    df_vp.to_csv(os.path.join(EXPORT_DIR, "virtual_patients.csv"), index=False)
    print(f"Done ({len(df_vp)} rows)")
    
    # 2. Simulation Runs
    print("  - simulation_runs.csv...", end=" ")
    df_runs = pd.read_sql_query("SELECT * FROM simulation_runs", conn)
    df_runs.to_csv(os.path.join(EXPORT_DIR, "simulation_runs.csv"), index=False)
    print(f"Done ({len(df_runs)} rows)")

    # 3. CGM Readings (Only for sim patients)
    print("  - cgm_readings.csv...", end=" ")
    # Filter for sim patients (SIM-%)
    query_cgm = """
        SELECT c.* 
        FROM cgm_readings c
        JOIN patients p ON c.patient_id = p.patient_id
        WHERE p.clinic_mrn LIKE 'SIM-%'
    """
    df_cgm = pd.read_sql_query(query_cgm, conn)
    df_cgm.to_csv(os.path.join(EXPORT_DIR, "cgm_readings.csv"), index=False)
    print(f"Done ({len(df_cgm)} rows)")

    # 4. Insulin Entries
    print("  - insulin_entries.csv...", end=" ")
    query_ins = """
        SELECT i.* 
        FROM insulin_entries i
        JOIN patients p ON i.patient_id = p.patient_id
        WHERE p.clinic_mrn LIKE 'SIM-%'
    """
    df_ins = pd.read_sql_query(query_ins, conn)
    df_ins.to_csv(os.path.join(EXPORT_DIR, "insulin_entries.csv"), index=False)
    print(f"Done ({len(df_ins)} rows)")

    # 5. Nutrition Events
    print("  - nutrition_events.csv...", end=" ")
    query_nut = """
        SELECT n.* 
        FROM nutrition_events n
        JOIN patients p ON n.patient_id = p.patient_id
        WHERE p.clinic_mrn LIKE 'SIM-%'
    """
    df_nut = pd.read_sql_query(query_nut, conn)
    df_nut.to_csv(os.path.join(EXPORT_DIR, "nutrition_events.csv"), index=False)
    print(f"Done ({len(df_nut)} rows)")

    conn.close()
    print("\nSelect these files in the 'exports' folder to share them.")

if __name__ == "__main__":
    export_simulation_data()
