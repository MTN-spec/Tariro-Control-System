from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List

@dataclass
class Patient:
    patient_id: str
    clinic_mrn: str
    dob: Optional[datetime] = None

@dataclass
class Device:
    device_id: int
    patient_id: str
    device_type: str  # 'CGM', 'Pump', 'Wearable'
    manufacturer: str
    serial_number: str

@dataclass
class GlucoseReading:
    patient_id: str
    device_id: int
    timestamp_utc: datetime
    glucose_value: int  # mg/dL
    trend_arrow: Optional[str] = None
    source_file: Optional[str] = None

@dataclass
class InsulinEntry:
    patient_id: str
    device_id: int
    timestamp_utc: datetime
    dose_type: str  # 'Basal', 'Bolus'
    amount_units: float
    duration_minutes: Optional[int] = 0

@dataclass
class ControlLog:
    patient_id: str
    timestamp_utc: datetime
    algorithm_version: str
    input_state: dict
    recommended_action: dict
    executed: bool = False

@dataclass
class NutritionEvent:
    patient_id: str
    timestamp_utc: datetime
    carbs_grams: Optional[int] = None
    activity_type: Optional[str] = None
    notes: Optional[str] = None
    simulation_run_id: Optional[int] = None

@dataclass
class Biometric:
    patient_id: str
    timestamp_utc: datetime
    metric_type: str  # 'HeartRate', 'Steps', 'Sleep', 'HRV'
    value: float
    source_device: Optional[str] = None

@dataclass
class VirtualPatient:
    label: str
    body_weight_kg: float
    insulin_sensitivity: float  # ISF: mg/dL per unit
    carb_ratio: float           # CR: grams per unit
    basal_rate: float           # U/hr
    target_glucose: int = 110
    k1: float = 0.065          # glucose absorption rate
    k2: float = 0.079          # glucose clearance rate
    ki: float = 0.0018         # insulin action rate
    ke: float = 0.138          # insulin elimination rate
    vp_id: Optional[int] = None
    patient_id: Optional[str] = None

@dataclass
class SimulationRun:
    vp_id: int
    start_time: datetime
    end_time: datetime
    duration_hours: float
    dt_minutes: float = 1.0
    cgm_sample_minutes: float = 5.0
    scenario: Optional[str] = None       # JSON string
    controller_type: str = 'open_loop'
    notes: Optional[str] = None
    run_id: Optional[int] = None

