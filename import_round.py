# import_round.py
# Loads a round from an Excel file. This is how you log every shot, not just scores.
# 1. Copy data/round_template.xlsx and fill it in.
# 2. Run:  python3 import_round.py
import pandas as pd

from checks import check_holes, check_round, check_shots
from database import create_tables
from rounds import save_round

COLUMNS = {
    "Round": ["golfer_name", "course_name", "round_date"],
    "Holes": ["hole_number", "par", "yardage", "score"],
    "Shots": ["hole_number", "shot_number", "shot_type", "club",
              "start_lie", "start_distance", "end_lie", "end_distance"]
}


def read_round_file(path):
    '''Read the three sheets. Returns (sheets, errors).'''
    sheets = {}
    errors = []
    for sheet_name, columns in COLUMNS.items():
        try:
            sheet = pd.read_excel(path, sheet_name=sheet_name)
        except FileNotFoundError:
            return {}, ["Could not find that file."]
        except ValueError:
            errors.append(f"Could not read the {sheet_name} sheet.")
            continue
        for column in columns:
            if column not in sheet.columns:
                errors.append(f"The {sheet_name} sheet is missing the column {column}.")
        # to_dict("records") turns the table into a list of dictionaries, one per row
        sheets[sheet_name] = sheet.dropna(how="all").to_dict("records")
    return sheets, errors


def import_round(path):
    '''Check the file and save the round. Returns (round_id, errors).'''
    sheets, errors = read_round_file(path)
    if len(errors) > 0:
        return None, errors
    if len(sheets["Round"]) != 1:
        return None, ["Round: fill in exactly one golfer_name, course_name, and round_date."]

    round_info, round_errors = check_round(sheets["Round"][0])
    holes, hole_errors = check_holes(sheets["Holes"])
    shots, shot_errors = check_shots(sheets["Shots"], holes)
    errors = round_errors + hole_errors + shot_errors
    if len(errors) > 0:
        return None, errors
    return save_round(round_info, holes, shots), []


if __name__ == "__main__":
    create_tables()
    file_path = input("Excel file to import: ").strip()
    new_id, problems = import_round(file_path)
    if len(problems) > 0:
        print("Round not imported. Fix these problems:")
        for problem in problems:
            print(" -", problem)
    else:
        print("Round imported!")
