# Daymark · Task Management Application

Daymark is a personal task workspace with a Kanban board and list view. Each account owns a private set of tasks.

## Run locally

1. Extract the source package and open a terminal in the folder containing `run.py`.
2. Run `python run.py` with Python 3.10 or later.
3. Open [Daymark](http://127.0.0.1:8000/tasks/) in Chrome.

The server creates a local SQLite database on startup. No packages need to be installed. If port 8000 is in use, run `python run.py --port 8080` and open the matching port.

## Try it

- Choose **Try with sample tasks** for a private sample board, or create an account to start with an empty workspace.
- Use **New task** to add a title, notes, priority, label, status, and optional due date.
- Open the title to edit or delete a task. Use its status selector to move it among **To do**, **In progress**, and **Done**.
- Switch between **Board** and **List**, search tasks, or filter by priority, due date, and completion.
- Reload to verify persistence. Sign out and register a second account to see that task records are isolated.

## Implementation

The responsive frontend uses HTML, CSS, and JavaScript and calls Python JSON endpoints. SQLite stores users, hashed sessions, and tasks. The server uses salted scrypt password hashes and scopes every task query and mutation to the signed-in account. Status changes update the board immediately after the API confirms the write. Open tabs refresh when reloaded.
