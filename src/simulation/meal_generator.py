"""
meal_generator.py
=================
Generates realistic daily meal schedules with random variability.

Each meal has:
  - time_offset_minutes: minutes from midnight
  - carbs_grams: carbohydrate content in grams

Supports configurable meal distributions (3 main meals + optional snacks).
"""

import random


# Default meal templates (time in minutes from midnight, carb range in grams)
DEFAULT_MEALS = {
    "breakfast": {"time": 7 * 60, "time_std": 30, "carbs_mean": 45, "carbs_std": 15},
    "lunch":     {"time": 12.5 * 60, "time_std": 30, "carbs_mean": 60, "carbs_std": 20},
    "dinner":    {"time": 18.5 * 60, "time_std": 45, "carbs_mean": 70, "carbs_std": 20},
}

SNACK_TEMPLATES = {
    "morning_snack":   {"time": 10 * 60,  "time_std": 20, "carbs_mean": 15, "carbs_std": 5},
    "afternoon_snack": {"time": 15.5 * 60, "time_std": 30, "carbs_mean": 20, "carbs_std": 8},
    "evening_snack":   {"time": 21 * 60,  "time_std": 30, "carbs_mean": 15, "carbs_std": 5},
}


def generate_daily_meals(rng: random.Random = None,
                         include_snacks: bool = True,
                         snack_probability: float = 0.5) -> list:
    """Generate one day's meal schedule.

    Args:
        rng:                Random instance for reproducibility
        include_snacks:     Whether to potentially include snacks
        snack_probability:  Probability of each snack occurring

    Returns:
        List of dicts: [{"time_minutes": int, "carbs_grams": int}, ...]
        Sorted by time.
    """
    if rng is None:
        rng = random.Random()

    meals = []

    # Always include 3 main meals
    for name, template in DEFAULT_MEALS.items():
        time_min = int(rng.gauss(template["time"], template["time_std"]))
        carbs = int(rng.gauss(template["carbs_mean"], template["carbs_std"]))
        time_min = max(0, min(1439, time_min))   # Clamp to 0-23:59
        carbs = max(10, min(150, carbs))           # Clamp to 10-150g
        meals.append({
            "time_minutes": time_min,
            "carbs_grams": carbs,
            "meal_type": name,
        })

    # Optionally include snacks
    if include_snacks:
        for name, template in SNACK_TEMPLATES.items():
            if rng.random() < snack_probability:
                time_min = int(rng.gauss(template["time"], template["time_std"]))
                carbs = int(rng.gauss(template["carbs_mean"], template["carbs_std"]))
                time_min = max(0, min(1439, time_min))
                carbs = max(5, min(50, carbs))
                meals.append({
                    "time_minutes": time_min,
                    "carbs_grams": carbs,
                    "meal_type": name,
                })

    meals.sort(key=lambda m: m["time_minutes"])
    return meals


def generate_multi_day_plan(days: int, seed: int = None,
                            include_snacks: bool = True) -> list:
    """Generate a multi-day meal plan.

    Args:
        days:           Number of days to simulate
        seed:           Random seed for reproducibility
        include_snacks: Whether to include snacks

    Returns:
        List of dicts, each with:
          - day: int (0-indexed)
          - time_minutes: int (minutes from start of that day)
          - total_minutes: int (minutes from simulation start)
          - carbs_grams: int
          - meal_type: str
    """
    rng = random.Random(seed)
    plan = []

    for day in range(days):
        daily_meals = generate_daily_meals(rng, include_snacks)
        for meal in daily_meals:
            plan.append({
                "day": day,
                "time_minutes": meal["time_minutes"],
                "total_minutes": day * 1440 + meal["time_minutes"],
                "carbs_grams": meal["carbs_grams"],
                "meal_type": meal["meal_type"],
            })

    return plan
