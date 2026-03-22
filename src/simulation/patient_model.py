"""
patient_model.py
================
Bergman Minimal Model for T1D glucose-insulin simulation.

Implements:
  - Bergman glucose dynamics: dG/dt = -(p1 + X)*G + p1*Gb + Ra/Vg
  - Insulin action variable X (above-basal insulin effect)
  - Simple subcutaneous insulin delay (single compartment)
  - Two-compartment gut meal absorption
  - Interstitial glucose delay for CGM

References:
  Bergman, R.N. et al. (1981). Quantitative estimation of insulin sensitivity.
  Dalla Man, C. et al. (2007). Meal simulation model.

Units: Glucose (mg/dL), Insulin (µU/mL), Time (min), Weight (kg), Carbs (mg)
"""

import random


class VirtualPatientModel:
    """Simulates glucose-insulin dynamics for one virtual T1D patient."""

    ADULT_DEFAULTS = {
        "body_weight_kg": 70.0,
        "insulin_sensitivity": 50.0,
        "carb_ratio": 10.0,
        "basal_rate": 1.0,            # U/hr
        "target_glucose": 110.0,      # mg/dL

        # Bergman glucose parameters
        "Gb": 110.0,                  # Basal glucose (mg/dL)
        "p1": 0.028,                  # Glucose effectiveness (1/min)
        "Vg": 1.6,                    # Glucose dist. volume (dL/kg)

        # Insulin parameters
        "Ib": 15.0,                   # Basal plasma insulin (µU/mL)
        "p2": 0.025,                  # Insulin action decay rate (1/min)
        "p3": 0.000013,               # Insulin sensitivity (1/min per µU/mL)

        # SC insulin: single-compartment delay
        "tau_sc": 55.0,               # SC absorption time constant (min)

        # Gut absorption
        "kgut": 0.0278,               # Stomach emptying (1/min)
        "kabs": 0.0278,               # Intestinal absorption (1/min)
        "f": 0.90,                    # Bioavailability fraction

        # CGM
        "kgi": 0.04,                  # CGM lag constant (1/min)
        "cgm_noise_std": 5.0,         # CGM noise std dev (mg/dL)
    }

    def __init__(self, params: dict = None):
        self.params = {**self.ADULT_DEFAULTS, **(params or {})}
        p = self.params

        self.Ib = p["Ib"]
        tau_sc = p["tau_sc"]
        self.k_sc = 1.0 / tau_sc if tau_sc > 0 else 0.02

        # At steady state: Isc = constant basal input / k_sc
        # Basal input in µU/mL/min:  (U/hr * 1e6 µU/U) / (60 min/hr * Vd_mL)
        # Vd for insulin ≈ 0.05 L/kg * BW * 1000 mL/L
        BW = p["body_weight_kg"]
        self.Vd_mL = 0.05 * BW * 1000.0  # ~3500 mL for 70 kg
        basal_uU_per_min = p["basal_rate"] * 1e6 / 60.0
        self.basal_input_rate = basal_uU_per_min / self.Vd_mL  # µU/mL/min

        Isc_ss = self.basal_input_rate / self.k_sc

        self.state = {
            "G":    p["Gb"],
            "Gi":   p["Gb"],
            "X":    0.0,
            "Isc":  Isc_ss,             # SC insulin compartment (µU/mL)
            "Ip":   p["Ib"],            # Plasma insulin (µU/mL)
            "Qsto": 0.0,               # Stomach carbs (mg)
            "Qgut": 0.0,               # Gut carbs (mg)
        }

    def step(self, dt: float, insulin_u_hr: float = 0.0,
             carbs_mg: float = 0.0, bolus_u: float = 0.0):
        """Advance by dt minutes. Returns copy of state dict."""
        p = self.params
        s = self.state
        BW = p["body_weight_kg"]

        # === MEAL ABSORPTION ===
        s["Qsto"] += carbs_mg

        dQsto = -p["kgut"] * s["Qsto"]
        dQgut = p["kgut"] * s["Qsto"] - p["kabs"] * s["Qgut"]
        Ra = p["f"] * p["kabs"] * s["Qgut"] / BW  # mg/kg/min → later /Vg → mg/dL/min

        # === SC INSULIN (single compartment) ===
        # Input: basal + bolus converted to µU/mL/min
        total_insulin_uU = (insulin_u_hr * 1e6 / 60.0) * dt + bolus_u * 1e6
        sc_input = total_insulin_uU / (self.Vd_mL * dt)  # µU/mL/min

        dIsc = sc_input - self.k_sc * s["Isc"]

        # === PLASMA INSULIN ===
        # Appearance from SC, clearance back to Ib
        n_clear = 0.23  # Insulin clearance rate (1/min)
        dIp = self.k_sc * s["Isc"] - n_clear * (s["Ip"] - self.Ib)

        # === INSULIN ACTION (Bergman X) ===
        dX = -p["p2"] * s["X"] + p["p3"] * max(0.0, s["Ip"] - self.Ib)

        # === GLUCOSE DYNAMICS (Bergman) ===
        # dG/dt = -(p1 + X)*G + p1*Gb + Ra/Vg
        Gb = p["Gb"]
        Vg = p["Vg"]
        dG = -(p["p1"] + s["X"]) * s["G"] + p["p1"] * Gb + Ra / Vg

        # === CGM (interstitial glucose) ===
        dGi = p["kgi"] * (s["G"] - s["Gi"])

        # === EULER INTEGRATION ===
        s["Qsto"] += dQsto * dt
        s["Qgut"] += dQgut * dt
        s["Isc"]  += dIsc * dt
        s["Ip"]   += dIp * dt
        s["X"]    += dX * dt
        s["G"]    += dG * dt
        s["Gi"]   += dGi * dt

        # Physiological clamps
        s["G"]    = max(30.0, min(600.0, s["G"]))
        s["Gi"]   = max(30.0, min(600.0, s["Gi"]))
        s["Ip"]   = max(0.0, s["Ip"])
        s["X"]    = max(0.0, s["X"])
        s["Isc"]  = max(0.0, s["Isc"])
        s["Qsto"] = max(0.0, s["Qsto"])
        s["Qgut"] = max(0.0, s["Qgut"])

        return dict(s)

    def read_cgm(self) -> float:
        """Noisy CGM reading."""
        noise = random.gauss(0, self.params["cgm_noise_std"])
        return max(30, round(self.state["Gi"] + noise))

    def plasma_glucose(self) -> float:
        return round(self.state["G"], 1)


def generate_patient_cohort(n: int, seed: int = 42) -> list:
    """Generate n diverse virtual patients."""
    rng = random.Random(seed)
    patients = []

    for i in range(n):
        bw = max(45, min(130, rng.gauss(75, 15)))
        isf = max(15, min(100, rng.gauss(45, 15)))
        cr = max(4, min(25, rng.gauss(12, 4)))
        basal = max(0.3, min(2.0, rng.gauss(0.9, 0.3)))
        target = rng.choice([100, 110, 120])
        Gb = max(80, min(140, target + rng.gauss(0, 5)))
        Ib = max(5, min(30, rng.gauss(15, 5)))

        params = {
            "body_weight_kg": round(bw, 1),
            "insulin_sensitivity": round(isf, 1),
            "carb_ratio": round(cr, 1),
            "basal_rate": round(basal, 2),
            "target_glucose": target,
            "Gb": round(Gb, 1),
            "Ib": round(Ib, 1),
            # ±15% kinetic variation
            "p1": round(0.028 * rng.uniform(0.85, 1.15), 4),
            "p2": round(0.025 * rng.uniform(0.85, 1.15), 4),
            "p3": round(0.000013 * rng.uniform(0.85, 1.15), 7),
            "tau_sc": round(55 * rng.uniform(0.85, 1.15), 1),
            "kgut": round(0.0278 * rng.uniform(0.85, 1.15), 4),
            "kabs": round(0.0278 * rng.uniform(0.85, 1.15), 4),
            "Vg": round(1.6 * rng.uniform(0.9, 1.1), 2),
            "cgm_noise_std": round(rng.uniform(3.0, 7.0), 1),
            "_label": f"Adult_{i+1:02d}",
        }
        patients.append(params)

    return patients
