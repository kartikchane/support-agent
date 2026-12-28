"""The actions the agent can take.

Security rule: every check is here in code, never only in the AI prompt.
`customer_id` always comes from the login, never from the AI, so even an AI
that has been fully tricked cannot reach another customer's order.

Each check is also recorded, so the chat page can show what was checked.
"""
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime

from app import db
from app.messages import say

SIGN_IN = say("sign_in")
RETURN_DAYS = {"electronics": 7}
DEFAULT_RETURN_DAYS = 10
NOT_RETURNABLE = {"innerwear", "earphones", "cosmetics", "food", "personalised"}


# A reply that is not in any language yet: a message name and its values.
Part = tuple[str, dict]


@dataclass
class Context:
    """Who is asking, and what has been checked so far."""
    customer_id: int | None
    checks: list[dict] = field(default_factory=list)

    def check(self, label: str, passed) -> bool:
        self.checks.append({"label": label, "ok": bool(passed)})
        return bool(passed)


@dataclass
class Outcome:
    parts: list[Part]
    checks: list[dict]

    def text(self, lang: str = "en") -> str:
        """The same result can be written in any language without doing the action again."""
        return "\n".join(say(key, lang, **values) for key, values in self.parts)

    def orders(self) -> list[dict]:
        """The orders in this result, for the cards on the chat page."""
        return [values for key, values in self.parts if key in ("order", "order_on")]


def _describe(order) -> Part:
    values = {"id": order["id"], "item": order["item"], "amount": f"{order['amount']:,}",
              "status": order["status"]}
    if order["delivered_at"]:
        return "order_on", {**values, "date": f"{datetime.fromisoformat(order['delivered_at']):%d %b %Y}"}
    return "order", values


def _find(con, ctx: Context, order_id: int):
    order = con.execute("SELECT * FROM orders WHERE id = ? AND customer_id = ?",
                        (order_id, ctx.customer_id)).fetchone()
    ctx.check("Order is in this customer's account", order)
    return order


def list_orders(ctx: Context) -> list[Part]:
    with db.connect() as con:
        rows = con.execute("SELECT * FROM orders WHERE customer_id = ? ORDER BY id",
                           (ctx.customer_id,)).fetchall()
    return [_describe(row) for row in rows] or [("no_orders", {})]


def get_order(ctx: Context, order_id: int) -> list[Part]:
    with db.connect() as con:
        order = _find(con, ctx, order_id)
        if not order:
            return [("not_found", {"id": order_id})]
        refund = con.execute("SELECT status FROM refunds WHERE order_id = ? ORDER BY id DESC",
                             (order_id,)).fetchone()
    parts = [_describe(order)]
    if refund:
        parts.append(("refund_status", {"status": refund["status"]}))
    return parts


def request_refund(ctx: Context, order_id: int, reason: str) -> list[Part]:
    """Creates a PENDING request. Only a person on the staff page can approve it."""
    with db.connect() as con:
        order = _find(con, ctx, order_id)
        if not order:
            return [("not_found", {"id": order_id})]
        if not ctx.check("Order has been delivered", order["status"] == "delivered"):
            return [("not_delivered", {"id": order_id})]
        if not ctx.check("This kind of item can be returned", order["category"] not in NOT_RETURNABLE):
            return [("not_returnable", {"item": order["item"]})]
        days = RETURN_DAYS.get(order["category"], DEFAULT_RETURN_DAYS)
        age = (db.now() - datetime.fromisoformat(order["delivered_at"])).days
        if not ctx.check(f"Inside the {days}-day return window", age < days):
            return [("window_closed", {"id": order_id, "days": days})]
        try:
            # The amount comes from the order, never from the AI or the customer.
            refund_id = con.execute(
                "INSERT INTO refunds (order_id, amount, reason, created_at) VALUES (?,?,?,?)",
                (order_id, order["amount"], reason[:300], db.now().isoformat())).lastrowid
        except sqlite3.IntegrityError:
            ctx.check("No other refund for this order", False)
            return [("already", {"id": order_id})]
        ctx.check("No other refund for this order", True)
    return [("refund_created", {"refund": refund_id, "id": order_id, "amount": f"{order['amount']:,}"})]


def create_ticket(ctx: Context, message: str) -> list[Part]:
    with db.connect() as con:
        ticket = con.execute("INSERT INTO tickets (customer_id, message, created_at) VALUES (?,?,?)",
                             (ctx.customer_id, message[:500], db.now().isoformat())).lastrowid
    return [("ticket", {"id": ticket})]


ACTIONS = {
    "list_orders": list_orders,
    "get_order": get_order,
    "request_refund": request_refund,
    "create_ticket": create_ticket,
}


def execute(name: str, args: dict, customer_id: int | None) -> Outcome:
    """Run one action safely, record its checks, and write it to the action log."""
    ctx = Context(customer_id)
    if not ctx.check("The agent is allowed to use this tool", name in ACTIONS):
        parts = [("unknown_action", {})]
    elif not ctx.check("Customer is signed in", customer_id is not None):
        parts = [("sign_in", {})]
    else:
        try:
            clean = {}
            if name in ("get_order", "request_refund"):
                clean["order_id"] = int(args["order_id"])
            if name == "request_refund":
                clean["reason"] = str(args.get("reason") or "Not given")
            if name == "create_ticket":
                clean["message"] = str(args["message"])
            parts = ACTIONS[name](ctx, **clean)
        except (KeyError, TypeError, ValueError, OverflowError):
            ctx.check("The details are valid", False)
            parts = [("bad_details", {})]
    outcome = Outcome(parts, ctx.checks)
    actor = f"customer {customer_id}" if customer_id else "visitor"
    db.log_action(actor, name, json.dumps(args, default=str, ensure_ascii=False), outcome.text())
    return outcome


def run(name: str, args: dict, customer_id: int | None) -> str:
    return execute(name, args, customer_id).text()


def _schema(name: str, description: str, **properties) -> dict:
    function = {"name": name, "description": description}
    if properties:  # some providers reject an empty list of properties
        function["parameters"] = {"type": "object", "properties": properties, "required": list(properties)}
    return {"type": "function", "function": function}


ORDER_ID = {"type": "integer", "description": "Order number, for example 101"}
SCHEMAS = [
    _schema("search_policy", "Answer a question about store rules, delivery, payments, returns or warranty.",
            question={"type": "string", "description": "A complete question, translated into English"}),
    _schema("off_topic", "Use when the message has nothing to do with this store, such as general "
            "knowledge, the weather, writing tasks or advice on other topics."),
    _schema("list_orders", "List the signed-in customer's orders."),
    _schema("get_order", "Get one order's status.", order_id=ORDER_ID),
    _schema("request_refund", "Ask staff to approve a refund. Use only when the customer clearly asks for one.",
            order_id=ORDER_ID, reason={"type": "string", "description": "The customer's reason"}),
    _schema("create_ticket", "Send a problem to the human support team.",
            message={"type": "string", "description": "The problem, in one or two sentences"}),
]
