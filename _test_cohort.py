from src.simulation.patient_model import generate_patient_cohort
import traceback

try:
    print("Generating cohort...")
    cohort = generate_patient_cohort(50, seed=2024)
    print(f"Generated {len(cohort)} patients.")
    print("First patient:", cohort[0])
except Exception:
    traceback.print_exc()
