import csv
import pandas as pd
from datetime import datetime, timezone
from typing import List, Dict, Any
import os

class DexcomParser:
    """Parses standard Dexcom CLARITY Export CSVs."""
    
    def parse(self, file_path: str) -> Dict[str, List[Dict]]:
        readings = []
        insulin_events = []
        nutrition_events = []

        # Lex search for header row (sometimes metadata is at top)
        header_row = 0
        with open(file_path, 'r', encoding='utf-8-sig') as f:
            lines = f.readlines()
            for i, line in enumerate(lines):
                if "Timestamp (Username)" in line or "Timestamp" in line:
                    header_row = i
                    break
        
        df = pd.read_csv(file_path, skiprows=header_row)
        
        # Normalize columns
        df.columns = [c.strip() for c in df.columns]
        
        for _, row in df.iterrows():
            if pd.isna(row.get('Timestamp (Username)')):
                 continue
                 
            # Timestamp parsing
            ts_str = row['Timestamp (Username)']
            try:
                # Dexcom format usually: YYYY-MM-DD HH:MM:SS
                dt = pd.to_datetime(ts_str).to_pydatetime()
                # Assuming local time input, simplified for prototype to set as UTC-naive or direct
                dt = dt.replace(tzinfo=timezone.utc) 
            except:
                continue

            # 1. Glucose Readings
            if 'Glucose Value (mg/dL)' in row and pd.notna(row['Glucose Value (mg/dL)']):
                val = row['Glucose Value (mg/dL)']
                if val > 10: # Filter errors (simple logic)
                    readings.append({
                        'timestamp_utc': dt,
                        'glucose_value': int(val),
                        'source_file': os.path.basename(file_path)
                    })

            # 2. Events (Carbs/Insulin)
            if 'Event Subtype' in row and pd.notna(row['Event Subtype']):
                event_type = str(row['Event Subtype']).lower()
                event_val = row.get('Event Value (mg/dL)', row.get('Event Value', 0))
                
                if 'insulin' in event_type:
                    if pd.notna(event_val):
                        insulin_events.append({
                            'timestamp_utc': dt,
                            'dose_type': 'Bolus' if 'fast' in event_type else 'Basal',
                            'amount_units': float(event_val)
                        })
                elif 'carbs' in event_type:
                     if pd.notna(event_val):
                        nutrition_events.append({
                            'timestamp_utc': dt,
                            'carbs_grams': int(float(event_val)),
                            'notes': 'imported from dexcom'
                        })

        return {
            'cgm_readings': readings,
            'insulin_entries': insulin_events,
            'nutrition_events': nutrition_events
        }

class LibreParser:
    """Parses Abbott LibreView Export CSVs."""
    
    def parse(self, file_path: str) -> Dict[str, List[Dict]]:
        readings = []
        insulin_events = []
        
        # Libre headers are usually on line 2-3
        header_row = 0
        with open(file_path, 'r', encoding='utf-8-sig') as f:
            lines = f.readlines()
            for i, line in enumerate(lines):
                if "Device Timestamp" in line:
                    header_row = i
                    break

        df = pd.read_csv(file_path, skiprows=header_row)
        
        for _, row in df.iterrows():
             if pd.isna(row.get('Device Timestamp')): continue
             
             ts_str = row['Device Timestamp']
             dt = pd.to_datetime(ts_str).to_pydatetime().replace(tzinfo=timezone.utc)

             # Historic Glucose (Continuous)
             if 'Historic Glucose mg/dL' in row and pd.notna(row['Historic Glucose mg/dL']):
                 readings.append({
                     'timestamp_utc': dt,
                     'glucose_value': int(row['Historic Glucose mg/dL']),
                     'source_file': os.path.basename(file_path),
                     'trend_arrow': 'Historic'
                 })
                 
             # Scan Glucose (Manual) - Optional: Treat as same series or different?
             # For now, append to same list
             if 'Scan Glucose mg/dL' in row and pd.notna(row['Scan Glucose mg/dL']):
                  readings.append({
                     'timestamp_utc': dt,
                     'glucose_value': int(row['Scan Glucose mg/dL']),
                     'source_file': os.path.basename(file_path),
                     'trend_arrow': 'Scan'
                 })

             # Insulin
             if 'Rapid-Acting Insulin (units)' in row and pd.notna(row['Rapid-Acting Insulin (units)']):
                 insulin_events.append({
                     'timestamp_utc': dt,
                     'dose_type': 'Bolus',
                     'amount_units': float(row['Rapid-Acting Insulin (units)'])
                 })

        return {
            'cgm_readings': readings,
            'insulin_entries': insulin_events,
            'nutrition_events': [] # TODO: Add carb column parsing for Libre
        }
