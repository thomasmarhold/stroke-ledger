-- DISTANCE UNITS (strokes gained convention):
--   A distance is measured in FEET when its lie is 'Green',
--   and in YARDS for every other lie.
--   start_distance uses start_lie's unit; end_distance uses end_lie's unit.
--   A holed shot has end_lie = 'Hole' and end_distance = 0.

-- source/external_id record where a course came from (e.g. 'OpenGolfAPI' and its id),
-- so the same course is never imported twice.
CREATE TABLE IF NOT EXISTS courses (
    course_id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_name TEXT NOT NULL,
    location TEXT,
    source TEXT,
    external_id TEXT,
    UNIQUE(course_name, location)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_courses_external
    ON courses(source, external_id) WHERE external_id IS NOT NULL;

-- A set of tees at a course (e.g. Blue, White), with its USGA rating and slope.
-- tee_color (e.g. 'blue') colors the tee button; gender is the rating's gender (Male/Female);
-- source is where the tees came from ('OpenGolfAPI' or 'Manual').
CREATE TABLE IF NOT EXISTS tee_sets (
    tee_set_id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL,
    tee_name TEXT NOT NULL COLLATE NOCASE,
    course_rating REAL CHECK (course_rating BETWEEN 50 AND 90),
    slope_rating INTEGER CHECK (slope_rating BETWEEN 55 AND 155),
    tee_color TEXT,
    gender TEXT,
    source TEXT,
    FOREIGN KEY (course_id) REFERENCES courses(course_id),
    UNIQUE(course_id, tee_name)
);

-- The course's scorecard: par, yardage, and handicap (stroke index) of each hole, per tee set.
CREATE TABLE IF NOT EXISTS tee_holes (
    tee_hole_id INTEGER PRIMARY KEY AUTOINCREMENT,
    tee_set_id INTEGER NOT NULL,
    hole_number INTEGER NOT NULL CHECK (hole_number BETWEEN 1 AND 18),
    par INTEGER NOT NULL CHECK (par BETWEEN 3 AND 5),
    yardage INTEGER CHECK (yardage > 0),
    handicap INTEGER CHECK (handicap BETWEEN 1 AND 18),
    FOREIGN KEY (tee_set_id) REFERENCES tee_sets(tee_set_id),
    UNIQUE(tee_set_id, hole_number)
);

-- Each golfer (you and your friends). Names are not case-sensitive.
CREATE TABLE IF NOT EXISTS golfers (
    golfer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    golfer_name TEXT NOT NULL UNIQUE COLLATE NOCASE
);

-- tee_set_id is optional: which tees were played, when known.
CREATE TABLE IF NOT EXISTS rounds (
    round_id INTEGER PRIMARY KEY AUTOINCREMENT,
    golfer_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    round_date TEXT NOT NULL,
    total_score INTEGER NOT NULL CHECK (total_score >= 1),
    tee_set_id INTEGER,
    FOREIGN KEY (golfer_id) REFERENCES golfers(golfer_id),
    FOREIGN KEY (course_id) REFERENCES courses(course_id),
    FOREIGN KEY (tee_set_id) REFERENCES tee_sets(tee_set_id)
);

-- yardage is the hole's length from the tees played (optional).
-- It is the starting distance for strokes gained when the tee shot is not logged.
-- par and yardage are COPIED from the course scorecard when a round is logged, so
-- correcting course data later never silently changes past rounds.
CREATE TABLE IF NOT EXISTS holes (
    hole_id INTEGER PRIMARY KEY AUTOINCREMENT,
    round_id INTEGER NOT NULL,
    hole_number INTEGER NOT NULL CHECK (hole_number BETWEEN 1 AND 18),
    par INTEGER NOT NULL CHECK (par BETWEEN 3 AND 5),
    score INTEGER NOT NULL CHECK (score >= 1),
    yardage INTEGER CHECK (yardage > 0),
    -- Quick stats (optional): number of putts, length of the first putt in FEET, and
    -- where the tee shot finished on a par 4 or 5. The first putt is a known ball
    -- position for strokes gained (see docs/strokes_gained_methodology.md).
    putts INTEGER CHECK (putts >= 0 AND putts < score),
    first_putt_feet REAL CHECK (first_putt_feet IS NULL OR (first_putt_feet > 0 AND putts >= 1)),
    fairway TEXT CHECK (fairway IS NULL OR (fairway IN ('Hit', 'Left', 'Right') AND par IN (4, 5))),
    FOREIGN KEY (round_id) REFERENCES rounds(round_id),
    UNIQUE(round_id, hole_number)
);

-- Each golfer's bag. COLLATE NOCASE treats '7 Iron' and '7 iron' as the same club.
-- Two golfers can both have a 'Driver'; one golfer cannot have two.
CREATE TABLE IF NOT EXISTS clubs (
    club_id INTEGER PRIMARY KEY AUTOINCREMENT,
    golfer_id INTEGER NOT NULL,
    club_name TEXT NOT NULL COLLATE NOCASE,
    FOREIGN KEY (golfer_id) REFERENCES golfers(golfer_id),
    UNIQUE(golfer_id, club_name)
);

CREATE TABLE IF NOT EXISTS shots (
    shot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    hole_id INTEGER NOT NULL,
    shot_number INTEGER NOT NULL CHECK (shot_number >= 1),
    shot_type TEXT NOT NULL
        CHECK (shot_type IN ('Drive', 'Approach', 'Chip', 'Putt', 'Penalty')),
    club_id INTEGER,
    start_distance REAL CHECK (start_distance >= 0),
    end_distance REAL CHECK (end_distance >= 0),
    start_lie TEXT
        CHECK (start_lie IN ('Tee', 'Fairway', 'Rough', 'Sand', 'Recovery', 'Green')),
    end_lie TEXT
        CHECK (end_lie IN ('Fairway', 'Rough', 'Sand', 'Recovery', 'Green', 'Hole',
                           'Penalty Area', 'Out of Bounds')),
    FOREIGN KEY (hole_id) REFERENCES holes(hole_id),
    FOREIGN KEY (club_id) REFERENCES clubs(club_id),
    UNIQUE(hole_id, shot_number)
);
