# Failure-to-Fix Post-mortem

Handling Missing Delivery Dates in EasyReturn AI

1. The Problem: Incorrect Classification of Missing Delivery Dates

During the development and testing of EasyReturn AI, an issue was identified while processing an order whose delivery status was marked as "Delivered" but whose delivery date was missing in the database.

Test Case: c07 – "I want to return ORD1007"

Order Details:

- Order ID: ORD1007
- Product: Python Handbook
- Order Status: Delivered
- Delivery Date: NULL (Missing)

When the agent processed this request, it correctly escalated the order for human review. However, it assigned an incorrect reason code.

Observed Result:

Parameter| Expected| Actual
Decision| escalated| escalated
Reason Code| MISSING_DELIVERY_DATE| INVALID_DELIVERY_DATE
Database State| Correct| Incorrect

The agent was unable to distinguish between a completely missing delivery date and an incorrectly formatted delivery date.

2. Evaluation: Identifying the Failure

I used the automated evaluation script to test the system:

## python eval/run_eval.py 

The evaluation identified an inconsistency in test case c07.

Evaluation scores before the correction:

Metric| Score
Decision Correct| 1.0
Reason Code Correct| 0.933
Database State Correct| 0.933
Approved vs. Escalated_Correct| 1.0

For c07, the individual scores were:

- decision_correct = 1.0
- reason_code_correct = 0.0
- db_state_correct = 0.0
- approved_vs_escalated_correct = 1.0

The evaluation demonstrated that although the overall routing decision was correct, the reason-code classification and corresponding database state were incorrect.

Evidence:

- Terminal output: "docs/langfuse_traces/06_Failure-to-fix evidence/18_BEFORE FIX_ORD1007.png"
- Langfuse trace: "docs/langfuse_traces/06_Failure-to-fix evidence/21_BEFORE FIX LANGFUSE INVALID_DELIVERY_DATE.png"

3. Root Cause Analysis

After investigating the policy-validation logic in "src/policy.py", I identified that the missing-delivery-date condition was not being handled before date conversion.

The system attempted to parse an empty delivery-date string using:

## delivered_on = datetime.strptime(delivery_text, "%Y-%m-%d").date()

Since an empty string cannot be converted into a valid date, Python raised a "ValueError".

The exception handler classified the situation as "INVALID_DELIVERY_DATE".

However, the actual issue was that the delivery date was unavailable, not that it had an incorrect format.

This highlighted the need for separate validation of missing dates and invalid dates.

4. Solution and Implementation

I corrected the policy-validation logic in "src/policy.py" by introducing an explicit check for missing delivery dates before attempting date conversion.

The corrected implementation is:

if delivery_text == "":
    return make_result(
        "escalated",
        "MISSING_DELIVERY_DATE",
        "The order is marked delivered, but its delivery date is missing."
    )

The existing validation for incorrectly formatted dates and future delivery dates was retained.

With this correction:

- Missing delivery dates are classified as "MISSING_DELIVERY_DATE".
- Incorrectly formatted dates are classified as "INVALID_DELIVERY_DATE".
- Future delivery dates are also escalated for human verification.

This ensures that incomplete order information is handled safely instead of being incorrectly classified.

5. Verification After the Fix

After implementing the correction, I reran the automated evaluation:

## python eval/run_eval.py

The expected result for c07 after correction is:

Parameter| Corrected Result
Decision| escalated
Reason Code| MISSING_DELIVERY_DATE
Review Status| Active
decision_correct| 1.0
reason_code_correct| 1.0
db_state_correct| 1.0

After-fix evidence:

- Terminal output: "docs/langfuse_traces/06_Failure-to-fix evidence/20_AFTER FIX_ORD1007.png"
- Langfuse trace: "docs/langfuse_traces/06_Failure-to-fix evidence/22_AFTER FIX LANGFUSE_MISSING_DELIVERY_DATE.png"

Overall evaluation results after correction: 
Metric| Score
Decision Correct| 1.0
Reason Code Correct| 1.0
Database State Correct| 1.0
Approved vs. Escalated_Correct| 1.0

The approved_vs_escalated_correct metric was evaluated on the 7 applicable approved/escalated cases, while the other three metrics were evaluated across all 15 test cases.

6. Key Learning and Improvement

This issue demonstrated that even when an AI agent makes the correct high-level decision, incorrect reason-code classification can affect database consistency and the reliability of the overall system.

I learned the importance of:

- Handling missing and invalid data as separate conditions.
- Applying deterministic validation before making return-policy decisions.
- Using human escalation whenever essential information is unavailable.
- Verifying both the agent's decision and the resulting database state through automated evaluation.
- Using Langfuse traces to investigate and monitor individual agent executions.

The correction improved the reliability of EasyReturn AI by ensuring that incomplete delivery information is identified accurately and routed for appropriate human review.