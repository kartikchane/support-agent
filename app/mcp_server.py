"""MCP server: lets other AI apps use the same tools as our agent.

    python -m app.mcp_server

The person who starts the server chooses the customer with MCP_CUSTOMER_ID.
The connected AI cannot choose or change it. Refunds still need staff approval.
"""
import os

from mcp.server.mcpserver import MCPServer

from app import db, tools
from app.answer import SupportAssistant

server = MCPServer("support-agent")
assistant = SupportAssistant()


def customer() -> int | None:
    value = os.getenv("MCP_CUSTOMER_ID", "")
    return int(value) if value.isdigit() else None


@server.tool()
def search_policy(question: str) -> str:
    """Answer a question about the store's rules, with its source."""
    answer = assistant.ask(question)
    names = ", ".join(s["id"] for s in answer.sources)
    return answer.text + (f"\nSource: {names}" if names else "")


@server.tool()
def list_orders() -> str:
    """List the customer's orders."""
    return tools.run("list_orders", {}, customer())


@server.tool()
def get_order(order_id: int) -> str:
    """Get the status of one order."""
    return tools.run("get_order", {"order_id": order_id}, customer())


@server.tool()
def request_refund(order_id: int, reason: str) -> str:
    """Ask staff to approve a refund for one order."""
    return tools.run("request_refund", {"order_id": order_id, "reason": reason}, customer())


@server.tool()
def create_ticket(message: str) -> str:
    """Send a problem to the human support team."""
    return tools.run("create_ticket", {"message": message}, customer())


if __name__ == "__main__":
    db.init()
    server.run()
