import argparse
import hashlib
import hmac
import json
import mimetypes
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, timedelta
from functools import partial
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parent
APPS = {"tasks": "task-management", "shop": "e-commerce", "blog": "blog-platform"}
AVAILABLE_APPS = {key: folder for key, folder in APPS.items() if (ROOT / folder / "index.html").is_file()}
STATUSES = ("todo", "doing", "done")
PRIORITIES = ("low", "medium", "high")
SESSION_TTL = 7 * 24 * 60 * 60
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'user'
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE,
    expiry INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE,
    title TEXT NOT NULL, description TEXT NOT NULL, status TEXT NOT NULL,
    priority TEXT NOT NULL, due_date TEXT NOT NULL, label TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
    category TEXT NOT NULL, price INTEGER NOT NULL CHECK(price >= 1),
    stock INTEGER NOT NULL CHECK(stock >= 0), image INTEGER NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users,
    total INTEGER NOT NULL, status TEXT NOT NULL, address TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS order_items (
    order_id INTEGER NOT NULL REFERENCES orders, product_id INTEGER NOT NULL REFERENCES products,
    name TEXT NOT NULL, price INTEGER NOT NULL, quantity INTEGER NOT NULL,
    PRIMARY KEY (order_id, product_id)
);
CREATE TABLE IF NOT EXISTS checkout_requests (
    user_id INTEGER NOT NULL REFERENCES users, request_id TEXT NOT NULL,
    order_id INTEGER NOT NULL REFERENCES orders, PRIMARY KEY (user_id, request_id)
);
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users,
    title TEXT NOT NULL, summary TEXT NOT NULL, body TEXT NOT NULL, category TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY, post_id INTEGER NOT NULL REFERENCES posts ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users, body TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS setup (name TEXT PRIMARY KEY);
"""


class APIError(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


@contextmanager
def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return f"{salt}:{digest.hex()}"


def public_user(row):
    return {key: row[key] for key in ("id", "name", "email", "role")}


def string_field(data, key, length, required=True):
    value = data.get(key, "")
    if not isinstance(value, str):
        raise APIError(400, f"{key.replace('_', ' ').capitalize()} must be text.")
    value = value.strip()
    if len(value) > length or (required and not value):
        raise APIError(400, f"Enter a valid {key.replace('_', ' ')} (up to {length} characters).")
    return value


def integer_field(data, key, minimum, maximum):
    value = data.get(key)
    if type(value) is not int or not minimum <= value <= maximum:
        raise APIError(400, f"{key.replace('_', ' ').capitalize()} must be between {minimum} and {maximum}.")
    return value


def choice_field(data, key, choices):
    value = data.get(key)
    if value not in choices:
        raise APIError(400, f"Select a valid {key.replace('_', ' ')}.")
    return value


def by_id(value):
    if not re.fullmatch(r"[1-9][0-9]{0,14}", value):
        raise APIError(404, "Record not found.")
    return int(value)


def find_one(db, query, params=()):
    row = db.execute(query, params).fetchone()
    if row is None:
        raise APIError(404, "Record not found.")
    return dict(row)


def rows(db, query, params=()):
    return [dict(row) for row in db.execute(query, params)]


def demo_tasks(db, user_id):
    examples = [
        ("Draft the project brief", "Outline the scope, milestones, and dependencies before the team kickoff.", "todo", "high", 1, "Planning"),
        ("Gather dashboard references", "Save a few dashboard examples for the design review.", "todo", "medium", 3, "Design"),
        ("Update the onboarding notes", "Add the local setup steps to the project README.", "todo", "low", 5, "Documentation"),
        ("Build the sign-in flow", "Connect the registration and login screens to the authentication API.", "doing", "high", 2, "Development"),
        ("Review mobile layouts", "Check the board and task editor at narrow screen widths.", "doing", "medium", 4, "Design"),
        ("Set up the repository", "Create a starting structure for the frontend and backend.", "done", "medium", -2, "Development"),
    ]
    today = date.today()
    db.executemany(
        "INSERT INTO tasks (user_id,title,description,status,priority,due_date,label) VALUES (?,?,?,?,?,?,?)",
        [(user_id, title, desc, status, priority, (today + timedelta(days=offset)).isoformat(), label)
         for title, desc, status, priority, offset, label in examples],
    )


def task_routes(db, method, parts, user, data):
    owner = user["id"]
    if not parts and method == "GET":
        return rows(db, "SELECT * FROM tasks WHERE user_id=? ORDER BY id DESC", (owner,))
    if not parts and method == "POST":
        values = task_fields(data)
        task_id = db.execute(
            "INSERT INTO tasks (title,description,status,priority,due_date,label,user_id) VALUES (?,?,?,?,?,?,?)",
            (*values, owner),
        ).lastrowid
        return 201, find_one(db, "SELECT * FROM tasks WHERE id=? AND user_id=?", (task_id, owner))
    if len(parts) == 1:
        task_id = by_id(parts[0])
        current = find_one(db, "SELECT * FROM tasks WHERE id=? AND user_id=?", (task_id, owner))
        if method == "GET":
            return current
        if method == "PATCH":
            status = choice_field(data, "status", STATUSES)
            db.execute("UPDATE tasks SET status=? WHERE id=? AND user_id=?", (status, task_id, owner))
            return {**current, "status": status}
        if method == "PUT":
            db.execute(
                "UPDATE tasks SET title=?,description=?,status=?,priority=?,due_date=?,label=? WHERE id=? AND user_id=?",
                (*task_fields(data), task_id, owner),
            )
            return find_one(db, "SELECT * FROM tasks WHERE id=? AND user_id=?", (task_id, owner))
        if method == "DELETE":
            db.execute("DELETE FROM tasks WHERE id=? AND user_id=?", (task_id, owner))
            return {"deleted": True}
    raise APIError(404, "Endpoint not found.")


def task_fields(data):
    due = string_field(data, "due_date", 10, False)
    if due:
        try:
            if date.fromisoformat(due).isoformat() != due:
                raise ValueError
        except ValueError:
            raise APIError(400, "Enter a valid due date.")
    return (
        string_field(data, "title", 100), string_field(data, "description", 1500, False),
        choice_field(data, "status", STATUSES), choice_field(data, "priority", PRIORITIES),
        due, string_field(data, "label", 35, False),
    )


def seed(db):
    if db.execute("SELECT 1 FROM setup WHERE name='initial'").fetchone():
        return
    editor = db.execute(
        "INSERT INTO users (name,email,password) VALUES (?,?,?)",
        ("The Common Room", "editor@sample.invalid", password_hash(secrets.token_urlsafe(32))),
    ).lastrowid
    from features import seed_content
    seed_content(db, editor)
    db.execute("INSERT INTO setup VALUES ('initial')")


class AppHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, db_path, secure, **kwargs):
        self.db_path = db_path
        self.secure = secure
        super().__init__(*args, **kwargs)

    def do_GET(self):
        self.handle_request()

    do_POST = do_GET
    do_PUT = do_GET
    do_PATCH = do_GET
    do_DELETE = do_GET

    def respond(self, status, body, content_type, headers=()):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.send_header("Cache-Control", "no-store")
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def json_response(self, status, data, headers=()):
        self.respond(status, json.dumps(data).encode(), "application/json; charset=utf-8", headers)

    def cookie(self, token, expiry):
        secure = "; Secure" if self.secure else ""
        return ("Set-Cookie", f"session={token}; Path=/; Max-Age={expiry}; HttpOnly; SameSite=Lax{secure}")

    def session_key(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        session = cookie.get("session")
        return hashlib.sha256(session.value.encode()).hexdigest() if session else None

    def read_data(self):
        if self.headers.get_content_type() != "application/json":
            raise APIError(415, "Send a JSON request.")
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536:
                raise APIError(413, "Request size is invalid.")
            data = json.loads(self.rfile.read(length))
        except (ValueError, UnicodeError):
            raise APIError(400, "Invalid JSON request.")
        if not isinstance(data, dict):
            raise APIError(400, "Send a JSON object.")
        return data

    def handle_request(self):
        request_url = urlsplit(self.path)
        parts = unquote(request_url.path).strip("/").split("/")
        try:
            if parts[0] != "api":
                return self.serve_static(parts, request_url.path)
            method = self.command
            if method != "GET" and self.headers.get("Sec-Fetch-Site") == "cross-site":
                raise APIError(403, "Cross-site writes are blocked.")
            data = self.read_data() if method != "GET" else {}
            with connect(self.db_path) as db:
                result = self.route(db, method, parts[1:], data)
            if isinstance(result, tuple):
                self.json_response(*result)
            else:
                self.json_response(HTTPStatus.OK, result)
        except APIError as exc:
            self.json_response(exc.status, {"error": exc.message})
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc):
                raise
            self.json_response(503, {"error": "The database is busy. Please try again."})

    def serve_static(self, parts, path):
        if self.command != "GET":
            raise APIError(405, "Method not allowed.")
        if parts == [""]:
            return self.respond(302, b"", "text/plain", [("Location", f"/{next(iter(AVAILABLE_APPS))}/")])
        app = parts[0]
        if app in AVAILABLE_APPS and len(parts) == 1 and not path.endswith("/"):
            return self.respond(302, b"", "text/plain", [("Location", f"/{app}/")])
        if app not in AVAILABLE_APPS and app != "shared":
            raise APIError(404, "Page not found.")
        base = ROOT / APPS.get(app, "shared")
        name = "/".join(parts[1:]) or "index.html"
        target = (base / name).resolve()
        if not target.is_relative_to(base) or not target.is_file() or target.suffix not in {
            ".html", ".css", ".js", ".jpg", ".png", ".webp", ".svg", ".woff2", ".ico",
        }:
            raise APIError(404, "Page not found.")
        mime = mimetypes.guess_type(target)[0] or "application/octet-stream"
        self.respond(200, target.read_bytes(), mime)

    def route(self, db, method, parts, data):
        key = self.session_key()
        user = db.execute(
            "SELECT users.* FROM sessions JOIN users ON users.id=sessions.user_id "
            "WHERE token_hash=? AND expiry>?", (key, int(time.time())),
        ).fetchone()
        if parts and parts[0] == "auth":
            return self.auth(db, method, parts[1:], user, key, data)
        if parts and parts[0] == "tasks" and "tasks" in AVAILABLE_APPS:
            if user is None:
                raise APIError(401, "Sign in to access your tasks.")
            return task_routes(db, method, parts[1:], user, data)
        if parts and parts[0] in ("shop", "blog") and parts[0] in AVAILABLE_APPS:
            from features import blog_routes, shop_routes
            route = shop_routes if parts[0] == "shop" else blog_routes
            return route(db, method, parts[1:], user, data)
        raise APIError(404, "Endpoint not found.")

    def auth(self, db, method, parts, user, key, data):
        if method == "GET" and parts == ["me"]:
            return {"user": public_user(user) if user else None}
        if method != "POST":
            raise APIError(404, "Endpoint not found.")
        if parts == ["logout"]:
            db.execute("DELETE FROM sessions WHERE token_hash=?", (key,))
            return 200, {"user": None}, [self.cookie("", 0)]
        if parts == ["register"]:
            name = string_field(data, "name", 60)
            email = string_field(data, "email", 254).lower()
            password = data.get("password", "")
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                raise APIError(400, "Enter a valid email address.")
            if not isinstance(password, str) or not 8 <= len(password) <= 128:
                raise APIError(400, "Use a password with 8 to 128 characters.")
            secret = password_hash(password)
            try:
                user_id = db.execute(
                    "INSERT INTO users (name,email,password) VALUES (?,?,?)", (name, email, secret),
                ).lastrowid
            except sqlite3.IntegrityError:
                raise APIError(409, "An account already uses this email.")
        elif parts == ["login"]:
            email = string_field(data, "email", 254).lower()
            password = data.get("password", "")
            if not isinstance(password, str) or len(password) > 128:
                raise APIError(400, "Enter a valid password.")
            account = db.execute("SELECT id,password FROM users WHERE email=?", (email,)).fetchone()
            stored = account["password"] if account else "0" * 32 + ":" + "0" * 128
            calculated = password_hash(password, stored.split(":")[0])
            if account is None or not hmac.compare_digest(stored, calculated):
                raise APIError(401, "Email or password is incorrect.")
            user_id = account["id"]
        elif parts == ["demo"]:
            if data.get("app") != "tasks" or "tasks" not in AVAILABLE_APPS:
                raise APIError(400, "Select the task demo.")
            secret = password_hash(secrets.token_urlsafe(32))
            user_id = db.execute(
                "INSERT INTO users (name,email,password) VALUES (?,?,?)",
                ("Demo user", f"{secrets.token_hex(12)}@demo.invalid", secret),
            ).lastrowid
            demo_tasks(db, user_id)
        else:
            raise APIError(404, "Endpoint not found.")
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        db.execute("DELETE FROM sessions WHERE token_hash=? OR expiry<=?", (key, now))
        db.execute("INSERT INTO sessions VALUES (?,?,?)",
                   (hashlib.sha256(token.encode()).hexdigest(), user_id, now + SESSION_TTL))
        user = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return (201 if parts in (["register"], ["demo"]) else 200,
                {"user": public_user(user)}, [self.cookie(token, SESSION_TTL)])


def main():
    parser = argparse.ArgumentParser(description="Run the internship projects.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, default=ROOT / "projects.sqlite3")
    parser.add_argument("--secure-cookies", action="store_true", help="Require HTTPS for session cookies")
    parser.add_argument("--admin", metavar="EMAIL", help="Promote an existing account and exit")
    args = parser.parse_args()
    with connect(args.db) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        seed(db)
        if args.admin:
            result = db.execute("UPDATE users SET role='admin' WHERE email=?", (args.admin.strip().lower(),))
            if not result.rowcount:
                parser.error("Register this email before promoting it.")
    if args.admin:
        print("Administrator role granted.")
        return
    handler = partial(AppHandler, db_path=args.db, secure=args.secure_cookies)
    with ThreadingHTTPServer((args.host, args.port), handler) as server:
        print(f"Listening on http://{args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


