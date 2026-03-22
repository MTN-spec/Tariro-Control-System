"""Quick diagnostic: run 60 minutes of simulation and print state at each step."""
import sys, os
sys.path.insert(0, os.path.abspath("."))
from src.simulation.patient_model import VirtualPatientModel, generate_patient_cohort

cohort = generate_patient_cohort(1, seed=42)
p = cohort[0]
model = VirtualPatientModel(p)

print(f"Params: BW={p['body_weight_kg']}, basal={p['basal_rate']}, Ib={p['Ib']}")
print(f"Initial: G={model.state['G']:.1f}, Ip={model.state['Ip']:.1f}, "
      f"Isc={model.state['Isc']:.1f}, X={model.state['X']:.6f}")
print()
print(f"{'Min':>4} {'G':>8} {'Gi':>8} {'Ip':>8} {'X':>10} {'Isc':>8}")

for minute in range(120):
    # Just basal, no meals
    model.step(1.0, insulin_u_hr=p["basal_rate"], carbs_mg=0.0, bolus_u=0.0)
    s = model.state
    if minute < 20 or minute % 10 == 0:
        print(f"{minute+1:>4} {s['G']:>8.1f} {s['Gi']:>8.1f} {s['Ip']:>8.1f} "
              f"{s['X']:>10.6f} {s['Isc']:>8.1f}")
