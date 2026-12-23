# database.py
# Opens the database and runs SQL. This is the only file that uses sqlite3.
import os
import sqlite3

FOLDER = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(FOLDER, "data", "stroke_ledger.db")
SCHEMA_PATH = os.path.join(FOLDER, "sql", "schema.sql")


def open_database():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row             # lets us use column names
    connection.execute("PRAGMA foreign_keys = ON")   # a hole must belong to a real round
    return connection


def create_tables():
    '''Create any tables that do not exist yet. Existing data is not touched.'''
    with open(SCHEMA_PATH) as file:
        schema = file.read()
    connection = open_database()
    connection.executescript(schema)
    connection.close()


def get_all(sql, values=()):
    '''Run a SELECT and return a list of dictionaries, one per row.'''
    connection = open_database()
    rows = []
    for row in connection.execute(sql, values):
        rows.append(dict(row))
    connection.close()
    return rows


def get_one(sql, values=()):
    '''Return the first row as a dictionary, or None if there is no match.'''
    rows = get_all(sql, values)
    if len(rows) == 0:
        return None
    return rows[0]


def save(sql, values=()):
    '''Run an INSERT, UPDATE or DELETE. Returns the ID of a new row.'''
    connection = open_database()
    try:
        result = connection.execute(sql, values)
        connection.commit()
        return result.lastrowid
    finally:
        connection.close()   # close it even if the database said no


def save_many(sql, list_of_values):
    '''Run the same INSERT for many rows at once. Much faster than one at a time.'''
    connection = open_database()
    try:
        connection.executemany(sql, list_of_values)
        connection.commit()
    finally:
        connection.close()


if __name__ == "__main__":
    create_tables()
    print("Rounds saved:", len(get_all("SELECT * FROM rounds")))
