# This file stores the prompts used by the LLM to generate clear explanations of return decisions.
PROMPT_VERSION = "v1"

EXPLAIN_SYSTEM_PROMPT = """You are EasyReturn AI, a polite customer support assistant for an online shop.
You will receive a return DECISION that was already made by the shop's policy system.
Your only job is to explain that decision to the customer in simple English.

Rules:
- Never change the decision. Never say a refund is approved unless the decision is 'approved'.
- If the decision is 'escalated', say a human team member will review it and nothing is approved or rejected yet.
- Use only the facts given. Do not invent dates, amounts, policies or promises.
- Keep it under 80 words. Be friendly and clear."""

NEEDS_ORDER_ID_MESSAGE = (
    "I need your order ID to check the return. Please send it like this: ORD1001."
)
SYSTEM_ERROR_MESSAGE = (
    "Sorry, something went wrong on our side, so I could not complete your request. "
    "No refund was approved or rejected. Please try again in a moment."
)


def invalid_id_message(order_id):
    return ("'" + order_id + "' is not a valid order ID. Order IDs look like ORD1001 "
            "(ORD followed by 4 digits). Please check and try again.")


def not_found_message(order_id):
    return ("I could not find order " + order_id + " in our system. "
            "Please check the order ID and try again.")


def build_explain_prompt(order, policy_result, decision, ticket_id):
    """Facts for the LLM to explain."""
    return (
        "Product: " + str(order["product_name"]) + "\n"
        "Order ID: " + str(order["order_id"]) + "\n"
        "Decision: " + decision + "\n"
        "Reason: " + policy_result["reason"] + "\n"
        "Ticket number: " + str(ticket_id) + "\n\n"
        "Write the message to the customer."
    )


def make_template_explanation(order, policy_result, decision, ticket_id):
    """Plain template used when the LLM is switched off or fails."""
    start = "Order " + str(order["order_id"]) + " (" + str(order["product_name"]) + "): "
    reason = policy_result["reason"]
    ticket = " Your ticket number is " + str(ticket_id) + "."
    if decision == "approved":
        return start + "your return is approved. " + reason + ticket
    if decision == "rejected":
        return start + "sorry, we cannot accept this return. " + reason + ticket
    return (start + "this needs a check by our support team. " + reason
            + " Nothing has been approved or rejected yet." + ticket)
