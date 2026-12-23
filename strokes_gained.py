# strokes_gained.py
# Strokes gained compares a shot to what a PGA Tour player would do from the same spot.
#   strokes gained = expected strokes before - expected strokes after - strokes used
# Example: a Tour player averages 2.0 strokes from 33 feet. If I two-putt, I gained 0.
# The full explanation and sources are in docs/strokes_gained_methodology.md.
# Distances are in FEET on the green and YARDS everywhere else.
import os

import pandas as pd

from database import FOLDER, get_all

BENCHMARK = pd.read_csv(os.path.join(FOLDER, "data", "benchmark_pga_tour.csv"))
AROUND_GREEN_YARDS = 30
CATEGORIES = ["Off the Tee", "Approach", "Around the Green", "Putting", "Multiple Shots", "Total"]


def get_expected_strokes(lie, distance):
    '''How many strokes a Tour player needs from here.
    Returns None if the distance is not covered by the table (no guessing).'''
    if lie == "Hole":
        return 0

    table = BENCHMARK[BENCHMARK["lie"] == lie].sort_values("distance")
    shorter = table[table["distance"] <= distance]
    longer = table[table["distance"] >= distance]
    if len(shorter) == 0 or len(longer) == 0:
        return None

    below = shorter.iloc[-1]        # closest row at or under the distance
    above = longer.iloc[0]          # closest row at or over the distance
    if below["distance"] == above["distance"]:
        return below["expected_strokes"]

    # Between two rows: 150 yards is halfway between 140 and 160, so go halfway
    part = (distance - below["distance"]) / (above["distance"] - below["distance"])
    return below["expected_strokes"] + part * (above["expected_strokes"] - below["expected_strokes"])


def get_category(lie, distance, par):
    if lie == "Green":
        return "Putting"
    if lie == "Tee" and par > 3:
        return "Off the Tee"
    if distance <= AROUND_GREEN_YARDS:
        return "Around the Green"
    return "Approach"


def get_positions(hole, shots):
    '''Every spot where we know the ball was: {stroke number: (lie, distance)}.

    Not every shot has to be logged. The yardage gives us the tee, and the putts
    plus the first putt distance give us the first putt. That is enough to start.
    '''
    positions = {}

    if hole["yardage"] is not None:
        positions[1] = ("Tee", hole["yardage"])
    if hole["putts"] and hole["first_putt_feet"] is not None:
        first_putt = hole["score"] - hole["putts"] + 1
        positions[first_putt] = ("Green", hole["first_putt_feet"])

    # Where a shot ended is where the next one started (unless it was lost)
    for shot in shots:
        if shot["shot_type"] == "Penalty" or shot["end_distance"] is None:
            continue
        if shot["end_lie"] not in [None, "Hole", "Penalty Area", "Out of Bounds"]:
            positions[shot["shot_number"] + 1] = (shot["end_lie"], shot["end_distance"])

    # Where a shot started is the most reliable, so it goes last and wins
    for shot in shots:
        if shot["shot_type"] == "Penalty":
            continue
        if shot["start_lie"] is not None and shot["start_distance"] is not None:
            positions[shot["shot_number"]] = (shot["start_lie"], shot["start_distance"])

    positions[hole["score"] + 1] = ("Hole", 0)
    return positions


def get_hole_strokes_gained(hole, shots):
    '''Strokes gained between each pair of known spots. Returns a list of dictionaries.'''
    positions = get_positions(hole, shots)
    stroke_numbers = sorted(positions)

    penalties = []
    for shot in shots:
        if shot["shot_type"] == "Penalty":
            penalties.append(shot["shot_number"])

    results = []
    for i in range(len(stroke_numbers) - 1):
        start = stroke_numbers[i]
        end = stroke_numbers[i + 1]
        start_lie, start_distance = positions[start]
        end_lie, end_distance = positions[end]
        strokes = end - start

        # If several shots happened in between, we cannot say which one was good
        real_shots = 0
        for number in range(start, end):
            if number not in penalties:
                real_shots += 1
        if real_shots > 1 and start_lie != "Green":
            category = "Multiple Shots"
        else:
            category = get_category(start_lie, start_distance, hole["par"])

        before = get_expected_strokes(start_lie, start_distance)
        after = get_expected_strokes(end_lie, end_distance)
        gained = None
        if before is not None and after is not None:
            gained = before - after - strokes
        results.append({"start": start, "category": category, "gained": gained})
    return results


def add_up_strokes_gained(holes):
    '''Add up strokes gained for a list of holes.

    Returns (totals, hole_counts, skipped). Skipped is how many parts of a hole
    were outside the table. "Total" only uses holes measured from tee to cup.
    '''
    totals = {}
    hole_counts = {}
    skipped = 0

    for hole in holes:
        shots = get_all("SELECT * FROM shots WHERE hole_id = ? ORDER BY shot_number", (hole["hole_id"],))
        results = get_hole_strokes_gained(hole, shots)

        hole_totals = {}
        complete = len(results) > 0 and results[0]["start"] == 1
        for result in results:
            if result["gained"] is None:
                skipped += 1
                complete = False
            else:
                category = result["category"]
                hole_totals[category] = hole_totals.get(category, 0) + result["gained"]
        if complete:
            hole_totals["Total"] = sum(hole_totals.values())

        for category, gained in hole_totals.items():
            totals[category] = totals.get(category, 0) + gained
            hole_counts[category] = hole_counts.get(category, 0) + 1

    return totals, hole_counts, skipped


if __name__ == "__main__":
    print("Expected strokes from 150 yards in the fairway:", get_expected_strokes("Fairway", 150))
    print("Expected putts from 10 feet:", get_expected_strokes("Green", 10))
