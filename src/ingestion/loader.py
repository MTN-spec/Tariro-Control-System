import sqlite3
import os
import sys
from .parsers import DexcomParser, LibreParser

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'src', 'database', 't1d_sensor_data.db')

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def ingest_file(file_path: str, patient_id: str, device_id: int):
    """Detects format and ingests file into DB."""
    
    print(f"Processing {file_path} for Patient {patient_id}...")
    
    # 1. Detect Format (Simple heuristic)
    parser = None
    with open(file_path, 'r', encoding='utf-8-sig') as f:
        header = f.read(1024)
        if "Timestamp (Username)" in header:
            print("Format Detected: Dexcom")
            parser = DexcomParser()
        elif "Device Timestamp" in header:
            print("Format Detected: LibreView")
            parser = LibreParser()
        else:
            print("Unknown format.")
            return

    # 2. Parse
    data = parser.parse(file_path)
    
    # 3. Insert into DB
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Insert CGM Readings
    count_cgm = 0
    for r in data['cgm_readings']:
        try:
            cursor.execute('''
                INSERT OR IGNORE INTO cgm_readings (patient_id, device_id, timestamp_utc, glucose_value, source_file)
                VALUES (?, ?, ?, ?, ?)
            ''', (patient_id, device_id, r['timestamp_utc'], r['glucose_value'], r['source_file']))
            count_cgm += 1
        except Exception as e:
            print(f"Error inserting row: {e}")

    # Insert Insulin Entries
    count_ins = 0
    for i in data['insulin_entries']:
        try:
            cursor.execute('''
                INSERT INTO insulin_entries (patient_id, timestamp_utc, dose_type, amount_units, device_id)
                VALUES (?, ?, ?, ?, ?)
            ''', (patient_id, i['timestamp_utc'], i['dose_type'], i['amount_units'], device_id))
            count_ins += 1
        except Exception as e:
            print(f"Error insulin: {e}")

    conn.commit()
    conn.close()
    
    print(f"Summary: Ingested {count_cgm} glucose readings and {count_ins} insulin entries.")

if __name__ == "__main__":
    # Example Usage: python -m src.ingestion.loader <file> <patient_id>
    if len(sys.argv) < 3:
        print("Usage: python -m src.ingestion.loader <csv_file> <patient_id_uuid>")
    else:
        # Dummy device ID 1 for now
        ingest_file(sys.argv[1], sys.argv[2], device_id=1)
