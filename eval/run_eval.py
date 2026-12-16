# This file runs automated agent evaluations and verifies decision accuracy and database state.
import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from src.agent.graph import run_return_agent
from src.config import OLLAMA_MODEL, langfuse_enabled
from src.database import count_requests, create_database, get_requests_for_order

DATASET_FILE = PROJECT_ROOT / "eval" / "dataset.json"
RESULTS_FILE = PROJECT_ROOT / "eval" / "results.json"
DATASET_NAME = "easyreturn-eval"

BINARY_DECISIONS = {"approved", "escalated"}


def check_database_state(case, count_before):
    """Check that the database contains exactly what we expect."""
    if not case["expect_ticket"]:
        return count_requests() == count_before

    rows = get_requests_for_order(case["order_id"])
    if len(rows) != 1:
        return False

    row = rows[0]

    if row["decision"] != case["expected_decision"]:
        return False

    if row["reason_code"] != case["expected_reason_code"]:
        return False

    if case["expected_decision"] == "escalated":
        return row["review_status"] == "pending"

    return row["review_status"] == "not_needed"


async def run_one_case(case, use_llm):
    """Run one test case and calculate evaluation scores."""
    count_before = count_requests()

    result = await run_return_agent(
        case["message"],
        "eval-" + case["id"],
        use_llm
    )

    scores = {
        "decision_correct": (
            1.0 if result["decision"] == case["expected_decision"] else 0.0
        ),
        "reason_code_correct": (
            1.0 if result["reason_code"] == case["expected_reason_code"] else 0.0
        ),
        "db_state_correct": (
            1.0 if check_database_state(case, count_before) else 0.0
        ),
    }

    # Binary classification: Approved vs Escalated.
    # Only cases with an expected binary decision are included.
    if case["expected_decision"] in BINARY_DECISIONS:
        actual_decision = result["decision"]

        scores["approved_vs_escalated_correct"] = (
            1.0 if actual_decision == case["expected_decision"] else 0.0
        )

    return {
        "case": case,
        "result": result,
        "scores": scores
    }


def upload_dataset(langfuse, cases):
    """Create the Langfuse Dataset."""
    try:
        langfuse.create_dataset(
            name=DATASET_NAME,
            description="EasyReturn AI test cases"
        )
    except Exception:
        pass

    for case in cases:
        langfuse.create_dataset_item(
            dataset_name=DATASET_NAME,
            id="easyreturn-" + case["id"],
            input={"message": case["message"]},
            expected_output={
                "decision": case["expected_decision"],
                "reason_code": case["expected_reason_code"]
            },
            metadata={"case_id": case["id"]}
        )


async def main(use_llm):
    cases = json.loads(DATASET_FILE.read_text(encoding="utf-8"))

    # WARNING: This resets the database before evaluation.
    create_database()

    print(
        "Database reset. Running",
        len(cases),
        "test cases (LLM explanations:",
        use_llm,
        ")"
    )

    outcomes = []

    if langfuse_enabled():
        from langfuse import get_client

        langfuse = get_client()
        upload_dataset(langfuse, cases)

        dataset = langfuse.get_dataset(DATASET_NAME)
        cases_by_id = {case["id"]: case for case in cases}

        run_name = (
            "easyreturn-"
            + OLLAMA_MODEL
            + "-"
            + datetime.now().strftime("%Y%m%d-%H%M%S")
        )

        for item in dataset.items:
            case = cases_by_id.get((item.metadata or {}).get("case_id"))

            if case is None:
                continue

            with item.run(run_name=run_name) as root_span:
                outcome = await run_one_case(case, use_llm)

                root_span.update_trace(
                    input=case["message"],
                    output={
                        "decision": outcome["result"]["decision"],
                        "reason_code": outcome["result"]["reason_code"]
                    }
                )

                for score_name, score_value in outcome["scores"].items():
                    root_span.score_trace(
                        name=score_name,
                        value=score_value
                    )

            outcomes.append(outcome)

        langfuse.flush()

    else:
        print(
            "Langfuse keys not found: "
            "running locally without a Langfuse Dataset run."
        )

        for case in cases:
            outcomes.append(await run_one_case(case, use_llm))

    # Sort results by case ID.
    outcomes.sort(key=lambda outcome: outcome["case"]["id"])

    # Print individual case results.
    print("\nCASE-WISE EVALUATION")
    print("Case | Expected -> Actual | Reason | DB | Binary Score")

    for outcome in outcomes:
        case = outcome["case"]
        result = outcome["result"]
        scores = outcome["scores"]

        all_ok = all(value == 1.0 for value in scores.values())

        binary_score = scores.get("approved_vs_escalated_correct")
        binary_display = (
            str(int(binary_score))
            if binary_score is not None
            else "N/A"
        )

        print(
            case["id"],
            "|",
            case["expected_decision"],
            "->",
            result["decision"],
            "|",
            result["reason_code"],
            "|",
            "DB ok" if scores["db_state_correct"] else "DB WRONG",
            "|",
            binary_display,
            "|",
            "PASS" if all_ok else "FAIL"
        )

    # Calculate the three full-dataset metrics.
    total = len(outcomes)

    summary = {}

    for score_name in [
        "decision_correct",
        "reason_code_correct",
        "db_state_correct"
    ]:
        summary[score_name] = (
            sum(o["scores"][score_name] for o in outcomes) / total
            if total else 0.0
        )

    # Calculate binary accuracy only on approved/escalated expected cases.
    binary_outcomes = [
        outcome for outcome in outcomes
        if "approved_vs_escalated_correct" in outcome["scores"]
    ]

    binary_total = len(binary_outcomes)

    summary["approved_vs_escalated_correct"] = (
        sum(
            outcome["scores"]["approved_vs_escalated_correct"]
            for outcome in binary_outcomes
        ) / binary_total
        if binary_total else 0.0
    )

    print("\nSUMMARY (1.0 = 100%):")

    for name, value in summary.items():
        print(" ", name, "=", round(value, 3))

    print(
        "\nBinary evaluation cases:",
        binary_total,
        "out of",
        total,
        "total cases"
    )

    # Save results.
    RESULTS_FILE.write_text(
        json.dumps(
            {
                "summary": summary,
                "binary_evaluation_cases": binary_total,
                "total_cases": total,
                "cases": [
                    {
                        "id": outcome["case"]["id"],
                        "decision": outcome["result"]["decision"],
                        "reason_code": outcome["result"]["reason_code"],
                        "scores": outcome["scores"]
                    }
                    for outcome in outcomes
                ]
            },
            indent=2
        ),
        encoding="utf-8"
    )

    print("\nSaved eval/results.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="skip Ollama and use template explanations (faster)"
    )

    args = parser.parse_args()

    asyncio.run(main(use_llm=not args.no_llm))