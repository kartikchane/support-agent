"""SQLite database: customers, orders, refunds, tickets, logins and the action log."""
import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "store.db"
SESSION_HOURS = 12

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
    salt TEXT NOT NULL, pin_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
    item TEXT NOT NULL, category TEXT NOT NULL, amount INTEGER NOT NULL,
    status TEXT NOT NULL, delivered_at TEXT);
CREATE TABLE IF NOT EXISTS refunds (
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id),
    amount INTEGER NOT NULL, reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL);
-- The database itself blocks two live refunds for one order.
CREATE UNIQUE INDEX IF NOT EXISTS one_live_refund ON refunds(order_id) WHERE status != 'rejected';
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
    message TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
    expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY, token_hash TEXT NOT NULL, role TEXT NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS action_log (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL,
    action TEXT NOT NULL, details TEXT NOT NULL, result TEXT NOT NULL);
-- One row per message, for the dashboard. The message text itself is not stored here.
CREATE TABLE IF NOT EXISTS chats (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, mode TEXT NOT NULL, lang TEXT NOT NULL,
    ms INTEGER NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
    outcome TEXT NOT NULL, tools TEXT NOT NULL);
"""


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def connect():
    """Open the database, save on success, undo on error, always close."""
    con = sqlite3.connect(os.getenv("DB_PATH") or DEFAULT_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        with con:
            yield con
    finally:
        con.close()


def hash_pin(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt.encode(), 200_000).hex()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def init() -> None:
    """Create the tables, and add made-up demo data the first time."""
    with connect() as con:
        con.executescript(SCHEMA)
        if con.execute("SELECT 1 FROM customers").fetchone():
            return
        for cid, name, email, pin in [
            (1, "Asha", "asha@example.com", "1111"),
            (2, "Ravi", "ravi@example.com", "2222"),
        ]:
            salt = secrets.token_hex(16)
            con.execute("INSERT INTO customers VALUES (?,?,?,?,?)",
                        (cid, name, email, salt, hash_pin(pin, salt)))
        ago = lambda days: (now() - timedelta(days=days)).isoformat()
        con.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?)", [
            (101, 1, "Cotton kurta", "clothing", 899, "delivered", ago(3)),
            (102, 1, "Wireless earphones", "earphones", 1499, "delivered", ago(2)),
            (103, 1, "Running shoes", "shoes", 2499, "shipped", None),
            (104, 1, "Smartphone", "electronics", 15999, "delivered", ago(9)),
            (201, 2, "Laptop backpack", "bags", 1299, "delivered", ago(4)),
            (202, 2, "Desk lamp", "electronics", 799, "processing", None),
        ])


def login(email: str, pin: str) -> tuple[str, str] | None:
    """Return (session token, name), or None if the details are wrong."""
    with connect() as con:
        row = con.execute("SELECT * FROM customers WHERE email = ?",
                          (email.strip().lower(),)).fetchone()
        # Hash even for an unknown email, so timing does not reveal who has an account.
        given = hash_pin(pin, row["salt"] if row else "none")
        if not row or not secrets.compare_digest(given, row["pin_hash"]):
            return None
        token = secrets.token_urlsafe(32)
        con.execute("DELETE FROM sessions WHERE expires_at < ?", (now().isoformat(),))
        con.execute("DELETE FROM messages WHERE token_hash NOT IN (SELECT token_hash FROM sessions)")
        con.execute("INSERT INTO sessions VALUES (?,?,?)",
                    (hash_token(token), row["id"],
                     (now() + timedelta(hours=SESSION_HOURS)).isoformat()))
        return token, row["name"]


def customer_for(token: str) -> int | None:
    with connect() as con:
        row = con.execute("SELECT customer_id FROM sessions WHERE token_hash = ? AND expires_at > ?",
                          (hash_token(token), now().isoformat())).fetchone()
    return row["customer_id"] if row else None


def logout(token: str) -> None:
    with connect() as con:
        con.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(token),))
        con.execute("DELETE FROM messages WHERE token_hash = ?", (hash_token(token),))


def save_message(token: str, role: str, text: str) -> None:
    with connect() as con:
        con.execute("INSERT INTO messages (token_hash, role, text) VALUES (?,?,?)",
                    (hash_token(token), role, text))


def recent_messages(token: str, limit: int = 6) -> list[dict]:
    with connect() as con:
        rows = con.execute("SELECT role, text FROM messages WHERE token_hash = ? "
                           "ORDER BY id DESC LIMIT ?", (hash_token(token), limit)).fetchall()
    return [{"role": r["role"], "content": r["text"]} for r in reversed(rows)]


def log_action(actor: str, action: str, details: str, result: str) -> None:
    with connect() as con:
        con.execute("INSERT INTO action_log (at, actor, action, details, result) VALUES (?,?,?,?,?)",
                    (now().isoformat(timespec="seconds"), actor, action, details[:500], result[:500]))


def log_chat(mode: str, lang: str, ms: int, input_tokens: int, output_tokens: int,
             outcome: str, tools: list[str]) -> None:
    """`outcome` is 'answered', 'refused' (it said "I don't know") or 'error'."""
    with connect() as con:
        con.execute("INSERT INTO chats (at, mode, lang, ms, input_tokens, output_tokens, outcome, tools) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (now().isoformat(), mode, lang, ms, input_tokens, output_tokens, outcome, ",".join(tools)))


def admin_overview() -> dict:
    with connect() as con:
        refunds = con.execute(
            "SELECT r.*, o.item, c.name AS customer FROM refunds r JOIN orders o ON o.id = r.order_id "
            "JOIN customers c ON c.id = o.customer_id ORDER BY r.status = 'pending' DESC, r.id DESC LIMIT 50")
        refunds = [dict(r) for r in refunds]
        tickets = [dict(r) for r in con.execute(
            "SELECT t.*, c.name AS customer FROM tickets t JOIN customers c ON c.id = t.customer_id "
            "ORDER BY t.id DESC LIMIT 50")]
        log = [dict(r) for r in con.execute("SELECT * FROM action_log ORDER BY id DESC LIMIT 50")]
    return {"refunds": refunds, "tickets": tickets, "log": log}


def decide_refund(refund_id: int, approve: bool) -> bool:
    """Only a pending refund can be decided, and only once."""
    with connect() as con:
        changed = con.execute("UPDATE refunds SET status = ? WHERE id = ? AND status = 'pending'",
                              ("approved" if approve else "rejected", refund_id)).rowcount
    return changed == 1
