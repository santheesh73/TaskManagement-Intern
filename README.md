# Daymark

**A focused workspace for planning and tracking personal tasks.**

Python 3.10+ · Vanilla JavaScript · SQLite · Responsive CSS

Daymark brings a private task board, a compact list view, and daily filters into one responsive interface. A Python JSON API persists tasks in SQLite and checks ownership for every task read or change.

![Daymark Kanban board with sample tasks, priorities, status selectors, and progress totals](docs/images/task-board.jpg)

<details>
<summary>Task editor</summary>

![Daymark task editor with description, status, priority, due date, and label fields](docs/images/task-editor.jpg)

</details>

## Features

| Capability | What you can do |
| --- | --- |
| Personal workspace | Register, sign in, and work with your own task records |
| Task lifecycle | Create, view, edit, and delete tasks with a confirmation step |
| Workflow | Move tasks among To do, In progress, and Done using status selectors |
| Planning | Set priorities, due dates, labels, and detailed notes |
| Views and filters | Switch between board and list, search, and filter by priority or date |
| Progress | See total, in-progress, and completed task counts |
| Demo mode | Open a separate sample workspace with six seeded tasks |

## Quick start

Install Python 3.10 or later with SQLite and scrypt support, plus Git to clone the source. The application uses the Python standard library and runs without a package installation or frontend build step.

```sh
git clone https://github.com/santheesh73/TaskManagement-Intern.git
cd TaskManagement-Intern
python run.py
```

Open the local application in your browser. On Windows, `py` can replace `python` when using the Python launcher.

[Open Daymark locally](http://127.0.0.1:8000/tasks/)

On the first run, the server creates `projects.sqlite3` in the repository root and initializes the schema and sample content. Later runs reuse that database. Create an account in the app to sign in. Stop the server with **Ctrl+C**.

## Demo walkthrough

1. Choose **Try with sample tasks** to explore a populated board, or create an account for an empty workspace.
2. Select **New task**, enter a title, and choose a priority, status, label, and optional due date.
3. Open a task title to edit its details. Use its status selector to move it between columns.
4. Try **List**, search, **Due today**, **Overdue**, and **Completed**.
5. Reload to confirm persistence. Sign into another account to verify that it has its own workspace.

Sample workspaces have their own server-side account and session. Each new demo creates a new set of example tasks.

## Architecture

```mermaid
flowchart LR
    Browser[HTML, CSS, JavaScript] -->|JSON over HTTP| API[Python request handler]
    API -->|Parameterized queries| Database[(SQLite)]
    API -->|Session cookie| Browser
```

The frontend and API share one origin. `server.py` handles HTTP, static files, validation, sessions, and database connections. `features.py` contains catalog, order, article, and comment handlers inherited from the shared internship starter. Available frontend folders determine which application routes are enabled in this repository.

### Data model

`tasks` belongs to `users` through `user_id`. Every task endpoint includes that owner in its database query. Task statuses are `todo`, `doing`, and `done`. Priorities are `low`, `medium`, and `high`. Dates use `YYYY-MM-DD`.

User accounts contain salted scrypt password hashes. Sessions expire after seven days, store a token hash in SQLite, and use an `HttpOnly` cookie with `SameSite=Lax`. The server validates input and applies ownership or role checks to protected resources.

### Repository layout

```text
TaskManagement-Intern/
├── run.py                 # Command-line entry point
├── server.py              # HTTP server, sessions, validation, and schema
├── features.py            # Shared application handlers and sample content
├── shared/
│   └── ui.js              # API client, forms, dialogs, and display helpers
├── task-management/
│   ├── index.html         # Application markup
│   ├── app.js             # Interaction and rendering logic
│   └── style.css          # Responsive styles
├── docs/images/           # Screenshots used in this README
└── README.md
```

## Configuration

```sh
python run.py --help
python run.py --port 8080 --db ./preview.sqlite3
```

| Argument | Default | Purpose |
| --- | --- | --- |
| `--host` | `127.0.0.1` | Bind address |
| `--port` | `8000` | HTTP port |
| `--db` | `projects.sqlite3` in the repository root | SQLite database location |
| `--secure-cookies` | Disabled | Add the Secure flag when serving through HTTPS |
| `--admin EMAIL` | Unset | Promote an existing account and exit |

Create the parent directory before selecting a database path in another folder. A relative `--db` path is resolved from the current working directory. If the default port is occupied, choose another port and update the browser URL.

## API reference

Requests that change data use `Content-Type: application/json`. Authentication uses the same-origin session cookie. Errors return a JSON object with an `error` message.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/auth/me` | Read the current session |
| POST | `/api/auth/register` | Create an account with name, email, and password |
| POST | `/api/auth/login` | Sign in with email and password |
| POST | `/api/auth/logout` | Clear the current session |
| GET | `/api/tasks` | List the current account's tasks |
| POST | `/api/tasks` | Create a task |
| GET | `/api/tasks/{id}` | Read an owned task |
| PUT | `/api/tasks/{id}` | Replace the editable task fields |
| PATCH | `/api/tasks/{id}` | Change task status |
| DELETE | `/api/tasks/{id}` | Delete an owned task |
| POST | `/api/auth/demo` | Create a sample workspace with `{"app":"tasks"}` |

## Verification

Create a task, edit its notes, move it to Done, filter for completed work, and reload. Sign out and confirm that task endpoints require a session. Use a second account to check ownership isolation.

The initial project verification covered API workflows, validation failures, and access control. This repository includes a manual walkthrough for reproducing those checks. The README images were captured from the running application with sample content.

## Running beyond a local demo

The included runtime uses Python's `ThreadingHTTPServer` for local development and review. Public deployment requires a deployment review, HTTPS termination, request and login rate limiting, monitoring, and a persistent database volume with tested backups. Enable `--secure-cookies` when the browser accesses the app over HTTPS.

SQLite database files and their journal files are excluded by `.gitignore`. Preserve the selected database between restarts. Accounts use email as a sign-in identifier. Email verification and password recovery would require additional implementation before a public account service.

### Current behavior

Updates appear after the API confirms a write. Other open tabs pick up changes on reload. Task movement uses status selectors. The demo button creates persistent sample records in the selected database.


## Author

Built by Santheesh S for the Thiranex Full Stack Development internship.

[GitHub profile](https://github.com/santheesh73)
