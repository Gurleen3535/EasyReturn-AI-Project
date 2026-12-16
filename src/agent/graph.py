# This file defines the LangGraph agent workflow for order retrieval, policy checking, decision routing and MCP tool execution.
import ast
import json
import re
import sys
from typing import TypedDict

from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.graph import END, START, StateGraph

from src.config import (
    DB_PATH,
    OLLAMA_MODEL,
    PROJECT_ROOT,
    RECURSION_LIMIT,
    get_langfuse_handler,
    get_llm,
    langfuse_enabled,
)

from src.prompts import (
    EXPLAIN_SYSTEM_PROMPT,
    NEEDS_ORDER_ID_MESSAGE,
    PROMPT_VERSION,
    SYSTEM_ERROR_MESSAGE,
    build_explain_prompt,
    invalid_id_message,
    make_template_explanation,
    not_found_message,
)


MCP_SERVER_PATH = PROJECT_ROOT / "src" / "agent" / "mcp_server.py"

# Only 3 tools are given to the agent (teacher requirement: maximum 4).
ALLOWED_TOOLS = [
    "read_query",
    "verify_return_policy",
    "log_ticket_decision",
]

# This is the name of the local prompt used to generate explanations.
PROMPT_NAME = "easyreturn-return-explanation"


class ReturnState(TypedDict, total=False):
    """Data that flows through the LangGraph workflow."""

    user_message: str
    session_id: str
    use_llm: bool
    order_id: str
    order: dict
    policy_result: dict
    decision: str
    reason_code: str
    explanation: str
    ticket_id: int
    error: str


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def result_to_text(result):
    """Convert MCP results into plain text."""

    if isinstance(result, str):
        return result

    if isinstance(result, list):
        parts = []

        for item in result:
            if isinstance(item, dict):
                parts.append(item.get("text", ""))
            else:
                parts.append(str(item))

        return "".join(parts)

    return str(result)


async def call_tool(tool, arguments, config):
    """Call an MCP tool and pass Langfuse callback configuration."""

    result = await tool.ainvoke(arguments, config=config)
    return result_to_text(result)


def system_error(message):
    """Return a safe system-error result."""

    return {
        "decision": "system_error",
        "reason_code": "SYSTEM_ERROR",
        "explanation": SYSTEM_ERROR_MESSAGE,
        "error": message,
    }


def create_trace_name(final_state):
    """
    Create a descriptive trace name.

    Examples:
    easyreturn-ORD1001-approved
    easyreturn-ORD1003-rejected
    easyreturn-ORD1009-escalated
    """

    order_id = final_state.get("order_id", "unknown-order")
    decision = final_state.get("decision", "unknown")

    return f"easyreturn-{order_id}-{decision}"


def create_trace_tags(final_state):
    """
    Add clear tags to identify the project, model and decision.
    """

    decision = final_state.get("decision", "unknown")

    return [
        "easyreturn",
        OLLAMA_MODEL,
        decision,
    ]


def create_trace_metadata(final_state, session_id, use_llm):
    """
    Store useful information in Langfuse trace metadata.
    """

    return {
        "project": "EasyReturn AI",
        "order_id": final_state.get("order_id"),
        "decision": final_state.get("decision"),
        "reason_code": final_state.get("reason_code"),
        "ticket_id": final_state.get("ticket_id"),
        "model": OLLAMA_MODEL,
        "llm_enabled": use_llm,
        "prompt_name": PROMPT_NAME,
        "prompt_version": PROMPT_VERSION,
        "session_id": session_id,
        "orchestration": "LangGraph Gatekeeper Policy-Routing Graph",
    }


# --------------------------------------------------
# ROUTING FUNCTIONS
# --------------------------------------------------

def stop_if_finished(state):
    """Stop if the request already has a final result."""

    if state.get("decision"):
        return "stop"

    return "continue"


def route_by_policy(state):
    """Route according to the deterministic policy result."""

    if state.get("decision"):
        return "stop"

    policy_decision = state["policy_result"]["decision"]

    if policy_decision == "approved":
        return "auto_approve"

    if policy_decision == "rejected":
        return "auto_reject"

    return "human_escalate"


# --------------------------------------------------
# BUILD LANGGRAPH WORKFLOW
# --------------------------------------------------

def build_graph(tools):
    """Build the EasyReturn AI policy-routing graph."""

    def extract_order_id_node(state):
        """Extract and validate the order ID."""

        match = re.search(
            r"\bord[-\s]?(\d+)",
            state["user_message"],
            re.IGNORECASE,
        )

        if match is None:
            return {
                "decision": "needs_info",
                "reason_code": "NO_ORDER_ID",
                "explanation": NEEDS_ORDER_ID_MESSAGE,
            }

        order_id = "ORD" + match.group(1)

        if len(match.group(1)) != 4:
            return {
                "order_id": order_id,
                "decision": "invalid_order_id",
                "reason_code": "BAD_ORDER_ID_FORMAT",
                "explanation": invalid_id_message(order_id),
            }

        return {"order_id": order_id}

    async def fetch_order_node(state, config):
        """Retrieve the order using the official SQLite MCP server."""

        order_id = state["order_id"]

        query = (
            "SELECT order_id, customer_name, product_name, category, price, "
            "order_status, delivery_date FROM orders "
            "WHERE order_id = '" + order_id + "'"
        )

        try:
            result = await call_tool(
                tools["read_query"],
                {"query": query},
                config,
            )

            rows = ast.literal_eval(result)

        except Exception as error:
            return system_error(
                "fetch_order failed: " + str(error)
            )

        if len(rows) == 0:
            return {
                "decision": "order_not_found",
                "reason_code": "ORDER_NOT_FOUND",
                "explanation": not_found_message(order_id),
            }

        return {"order": rows[0]}

    async def check_policy_node(state, config):
        """Verify return eligibility using the deterministic policy tool."""

        order = state["order"]

        arguments = {
            "order_id": order["order_id"],
            "order_status": order["order_status"] or "",
            "delivery_date": order["delivery_date"] or "",
            "category": order["category"] or "",
            "price": float(order["price"] or 0),
        }

        try:
            result = await call_tool(
                tools["verify_return_policy"],
                arguments,
                config,
            )

            return {"policy_result": json.loads(result)}

        except Exception as error:
            return system_error(
                "check_policy failed: " + str(error)
            )

    async def save_ticket(state, config, decision):
        """Save the approved, rejected or escalated decision."""

        policy_result = state["policy_result"]

        arguments = {
            "order_id": state["order_id"],
            "decision": decision,
            "reason_code": policy_result["reason_code"],
            "explanation": policy_result["reason"],
            "session_id": state["session_id"],
        }

        try:
            result = await call_tool(
                tools["log_ticket_decision"],
                arguments,
                config,
            )

            ticket_id = json.loads(result)["ticket_id"]

        except Exception as error:
            return system_error(
                "saving ticket failed: " + str(error)
            )

        return {
            "decision": decision,
            "reason_code": policy_result["reason_code"],
            "ticket_id": ticket_id,
        }

    async def auto_approve_node(state, config):
        return await save_ticket(state, config, "approved")

    async def auto_reject_node(state, config):
        return await save_ticket(state, config, "rejected")

    async def human_escalate_node(state, config):
        return await save_ticket(state, config, "escalated")

    async def explain_node(state, config):
        """Generate the final customer explanation without changing the decision."""

        decision = state["decision"]

        if decision == "system_error":
            return {"explanation": SYSTEM_ERROR_MESSAGE}

        # Some requests stop before an order is retrieved.
        if not state.get("order") or not state.get("policy_result"):
            return {"explanation": state.get("explanation", "")}

        order = state["order"]
        policy_result = state["policy_result"]
        ticket_id = state["ticket_id"]

        template_text = make_template_explanation(
            order,
            policy_result,
            decision,
            ticket_id,
        )

        # No-LLM evaluation uses deterministic template explanations.
        if not state.get("use_llm", True):
            return {"explanation": template_text}

        try:
            messages = [
                ("system", EXPLAIN_SYSTEM_PROMPT),
                (
                    "human",
                    build_explain_prompt(
                        order,
                        policy_result,
                        decision,
                        ticket_id,
                    ),
                ),
            ]

            response = await get_llm().ainvoke(
                messages,
                config=config,
            )

            explanation = re.sub(
                r"<think>.*?</think>",
                "",
                str(response.content),
                flags=re.DOTALL,
            ).strip()

            if not explanation:
                return {"explanation": template_text}

            return {"explanation": explanation}

        except Exception:
            # The deterministic explanation is the fallback.
            return {"explanation": template_text}

    graph = StateGraph(ReturnState)

    graph.add_node("extract_order_id", extract_order_id_node)
    graph.add_node("fetch_order", fetch_order_node)
    graph.add_node("check_policy", check_policy_node)
    graph.add_node("auto_approve", auto_approve_node)
    graph.add_node("auto_reject", auto_reject_node)
    graph.add_node("human_escalate", human_escalate_node)
    graph.add_node("explain", explain_node)

    graph.add_edge(START, "extract_order_id")

    graph.add_conditional_edges(
        "extract_order_id",
        stop_if_finished,
        {
            "stop": END,
            "continue": "fetch_order",
        },
    )

    graph.add_conditional_edges(
        "fetch_order",
        stop_if_finished,
        {
            "stop": END,
            "continue": "check_policy",
        },
    )

    graph.add_conditional_edges(
        "check_policy",
        route_by_policy,
        {
            "auto_approve": "auto_approve",
            "auto_reject": "auto_reject",
            "human_escalate": "human_escalate",
            "stop": END,
        },
    )

    graph.add_edge("auto_approve", "explain")
    graph.add_edge("auto_reject", "explain")
    graph.add_edge("human_escalate", "explain")
    graph.add_edge("explain", END)

    return graph.compile()


# --------------------------------------------------
# LOAD MCP TOOLS
# --------------------------------------------------

async def load_tools():
    """Connect to SQLite MCP and the local FastMCP server."""

    client = MultiServerMCPClient({
        "sqlite": {
            "transport": "stdio",
            "command": "uvx",
            "args": [
                "--with",
                "mcp<2",
                "mcp-server-sqlite",
                "--db-path",
                str(DB_PATH),
            ],
        },
        "returns": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [str(MCP_SERVER_PATH)],
        },
    })

    all_tools = await client.get_tools()

    tools = {}

    for tool in all_tools:
        if tool.name in ALLOWED_TOOLS:
            tools[tool.name] = tool

    for name in ALLOWED_TOOLS:
        if name not in tools:
            raise RuntimeError(
                "MCP tool '" + name +
                "' was not found. Check uvx and the database."
            )

    return tools


# --------------------------------------------------
# FORMAT FINAL RESULT
# --------------------------------------------------

def make_result(final_state, session_id):
    """Keep the fields needed by the app and evaluation script."""

    return {
        "decision": final_state.get("decision", "system_error"),
        "reason_code": final_state.get("reason_code"),
        "explanation": final_state.get("explanation", ""),
        "ticket_id": final_state.get("ticket_id"),
        "order": final_state.get("order"),
        "policy_result": final_state.get("policy_result"),
        "error": final_state.get("error"),
        "session_id": session_id,
        "trace_id": None,
    }


# --------------------------------------------------
# MAIN AGENT ENTRY POINT
# --------------------------------------------------

async def run_return_agent(user_message, session_id, use_llm=True):
    """Run EasyReturn AI and record a descriptive Langfuse trace."""

    tools = await load_tools()

    graph = build_graph(tools)

    start_state = {
        "user_message": user_message,
        "session_id": session_id,
        "use_llm": use_llm,
    }

    config = {
        "recursion_limit": RECURSION_LIMIT,
    }

    # Run without Langfuse if credentials are not configured.
    if not langfuse_enabled():
        final_state = await graph.ainvoke(
            start_state,
            config=config,
        )

        return make_result(final_state, session_id)

    from langfuse import get_client

    langfuse = get_client()

    # Attach Langfuse callback to capture graph and tool observations.
    config["callbacks"] = [get_langfuse_handler()]

    # Start the trace. Its final name and tags are updated after the decision.
    with langfuse.start_as_current_span(
        name="easyreturn-request"
    ) as span:

        final_state = await graph.ainvoke(
            start_state,
            config=config,
        )

        result = make_result(final_state, session_id)

        trace_name = create_trace_name(final_state)
        trace_tags = create_trace_tags(final_state)

        trace_metadata = create_trace_metadata(
            final_state,
            session_id,
            use_llm,
        )

        # Update the complete trace with its final decision and details.
        span.update_trace(
            name=trace_name,
            session_id=session_id,
            input={
                "customer_message": user_message,
                "order_id": final_state.get("order_id"),
            },
            output={
                "decision": result["decision"],
                "reason_code": result["reason_code"],
                "explanation": result["explanation"],
                "ticket_id": result["ticket_id"],
            },
            tags=trace_tags,
            metadata=trace_metadata,
        )

        result["trace_id"] = span.trace_id

    # Send the completed trace to Langfuse.
    langfuse.flush()

    return result
