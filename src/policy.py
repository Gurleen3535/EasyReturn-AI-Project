# This file contains deterministic business rules for approving, rejecting, or escalating return requests.
from datetime import date, datetime

# Return window (in days) for each product category
RETURN_WINDOWS = {"electronics": 10, "fashion": 30, "home": 30, "books": 15}

# Categories that can never be returned
NON_RETURNABLE_CATEGORIES = ["innerwear", "grocery", "digital"]

# Up to this many days after the window ends, a human decides
GRACE_DAYS = 3

# Orders at or above this price (in rupees) always need a human check
HIGH_VALUE_LIMIT = 50000


def make_result(decision, reason_code, reason, days_since_delivery=None, window_days=None):
    """Build the result dictionary returned by check_policy."""
    return {
        "decision": decision,  # approved / rejected / escalated
        "reason_code": reason_code,
        "reason": reason,
        "days_since_delivery": days_since_delivery,
        "window_days": window_days,
    }


def check_policy(order_status, delivery_date, category, price, already_requested=False, today=None):
    """Decide: approved, rejected or escalated (needs a human)."""
    if today is None:
        today = date.today()

    status = (order_status or "").strip().lower()
    category_key = (category or "").strip().lower()
    delivery_text = (delivery_date or "").strip()

    # Rule 1-3: order state problems -> reject
    if status == "cancelled":
        return make_result("rejected", "ORDER_CANCELLED",
                           "This order was cancelled, so there is nothing to return.")
    if status == "returned":
        return make_result("rejected", "ALREADY_RETURNED",
                           "This order has already been returned and refunded.")
    if status != "delivered":
        return make_result("rejected", "NOT_DELIVERED",
                           "This order has not been delivered yet, so it cannot be returned. "
                           "You can cancel it instead.")

    # Rule 4: a return request already exists for this order
    if already_requested:
        return make_result("rejected", "DUPLICATE_REQUEST",
                           "A return request for this order already exists.")

    # Rule 5-7: missing or strange delivery date -> a human must check
    if delivery_text == "":
        return make_result("escalated", "MISSING_DELIVERY_DATE",
                           "The order is marked delivered, but its delivery date is missing.")
    try:
        delivered_on = datetime.strptime(delivery_text, "%Y-%m-%d").date()
    except ValueError:
        return make_result("escalated", "INVALID_DELIVERY_DATE",
                           "The delivery date '" + delivery_text + "' is not a valid date.")

    days_since_delivery = (today - delivered_on).days
    if days_since_delivery < 0:
        return make_result("escalated", "INVALID_DELIVERY_DATE",
                           "The delivery date is in the future, which looks like a data error.")

    # Rule 8: non-returnable category
    if category_key in NON_RETURNABLE_CATEGORIES:
        return make_result("rejected", "NON_RETURNABLE_CATEGORY",
                           "Items in the " + category + " category cannot be returned.",
                           days_since_delivery)

    # Rule 9: category we have no policy for -> human
    if category_key not in RETURN_WINDOWS:
        return make_result("escalated", "UNKNOWN_CATEGORY",
                           "We have no return policy for the category '" + str(category) + "'.",
                           days_since_delivery)

    # Rule 10: return window
    window_days = RETURN_WINDOWS[category_key]
    if days_since_delivery > window_days + GRACE_DAYS:
        return make_result("rejected", "WINDOW_EXPIRED",
                           "Delivered " + str(days_since_delivery) + " days ago, but the "
                           + category + " return window is " + str(window_days) + " days.",
                           days_since_delivery, window_days)
    if days_since_delivery > window_days:
        return make_result("escalated", "BORDERLINE_WINDOW",
                           "Delivered " + str(days_since_delivery) + " days ago; the "
                           + category + " window is " + str(window_days)
                           + " days, so it is just outside the window.",
                           days_since_delivery, window_days)

    # Rule 11: very expensive orders always get a human check
    if price >= HIGH_VALUE_LIMIT:
        return make_result("escalated", "HIGH_VALUE_ORDER",
                           "The order value is high, so a person must review it before refund.",
                           days_since_delivery, window_days)

    # Rule 12: everything is fine
    return make_result("approved", "WITHIN_WINDOW",
                       "Delivered " + str(days_since_delivery) + " days ago, which is inside the "
                       + str(window_days) + "-day " + category + " return window.",
                       days_since_delivery, window_days)
