# This file defines the custom FastMCP server for return-policy verification and decision ticket logging.
import json
import sys
from pathlib import Path

# Make "src" importable when this file is started as a separate process
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from fastmcp import FastMCP

from src.database import has_open_request, save_return_request
from src.policy import check_policy

mcp = FastMCP("EasyReturn Tools")


@mcp.tool
def verify_return_policy(order_id: str, order_status: str, delivery_date: str,
                         category: str, price: float) -> str:
    """Check the return policy for one order. Use an empty string if delivery_date is unknown.
    Returns JSON with decision (approved/rejected/escalated), reason_code and reason."""
    already_requested = has_open_request(order_id)
    result = check_policy(order_status, delivery_date, category, price, already_requested)
    return json.dumps(result)


@mcp.tool
def log_ticket_decision(order_id: str, decision: str, reason_code: str,
                        explanation: str, session_id: str) -> str:
    """Save a return decision (approved, rejected or escalated) as a ticket in the database.
    Returns JSON with the new ticket_id."""
    if decision not in ["approved", "rejected", "escalated"]:
        return json.dumps({"error": "decision must be approved, rejected or escalated"})
    ticket_id = save_return_request(order_id, decision, reason_code, explanation, session_id)
    return json.dumps({"ticket_id": ticket_id})


if __name__ == "__main__":
    mcp.run()  # stdio transport (default)
