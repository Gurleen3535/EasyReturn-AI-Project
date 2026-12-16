## EasyReturn AI – E-Commerce Return & Refund Decision Agent

Track: Agent
Topic: E-Commerce Return & Refund Decision Agent
Orchestration Pattern: Gatekeeper / Policy-Routing Graph (LangGraph)
LLM: Ollama "gemma3:4b" ("num_ctx=8192")
Demo Video (10 minutes): Video Format MP4
"Watch the project demonstration"=https://drive.google.com/file/d/1EjKxaDTmXCNYTH-a9XAlU7gg64rCzJFE/view?usp=sharing

---

1. Problem Statement

Customers often need to know whether an order is eligible for a return or refund. EasyReturn AI is an agent-based application that reads order details from a local SQLite database, applies deterministic return-policy rules, and routes each request to the appropriate decision path.

The system can:

- Automatically approve eligible return requests.
- Reject requests that violate return-policy conditions.
- Escalate uncertain or exceptional cases for human review.
- Save the decision and reason in the database.
- Generate a simple explanation for the customer.

Important: The LLM does not make the return eligibility decision. Policy validation is deterministic; the LLM is used only to explain the result.

2. Architecture and Orchestration

Pattern: Gatekeeper / Policy-Routing Graph using LangGraph.

Workflow:

"extract_order_id → fetch_order → check_policy → auto_approve / auto_reject / human_escalate → explain"

The agent follows these steps:

1. Extracts the order ID from the customer's request.
2. Retrieves the matching order from SQLite using MCP.
3. Checks the return conditions using deterministic policy rules.
4. Routes the request according to the policy result.
5. Logs the decision and generates a customer-friendly explanation.

MCP and Tools

- Official SQLite MCP Server: "mcp-server-sqlite", using the "read_query" tool to retrieve order information.
- Custom FastMCP Server: "src/agent/mcp_server.py", providing:
  - "verify_return_policy"
  - "log_ticket_decision"

The agent uses 3 tools in total, within the assignment limit of 4 tools, and sets "recursion_limit=6".

Observability

Langfuse is integrated using the Langfuse CallbackHandler. Traces capture agent execution, tool activity, inputs and outputs, session information, and available latency and token-usage information. Traces are tagged according to decision outcomes.

3. Technology Stack

- Python 3.12
- Ollama – "gemma3:4b"
- LangChain
- LangGraph
- MCP and FastMCP
- SQLite
- Streamlit
- Langfuse
- VS Code

4. Project Setup and Execution

Run the following commands from the project root directory in the VS Code terminal.

Prerequisites

- Python 3.12
- Ollama installed
- Git (optional, for repository management)

Installation

ollama pull gemma3:4b

python -m venv .venv

.venv\Scripts\Activate.ps1

pip install -r requirements.txt

copy .env.example .env

Add your own Langfuse credentials to ".env".

Initialize the Database:

python src/init_db.py

Launch the Application:

streamlit run src/app.py

Open the local URL displayed in the terminal to use the application.

5. Automated Evaluation

The evaluation dataset contains 15 curated test cases, and the SQLite database contains 15 seeded sample orders covering different return-policy scenarios and edge cases.

Run the evaluation using:

python eval/run_eval.py

For faster evaluation without LLM explanations:

python eval/run_eval.py --no-llm

Evaluation Results

Latest successful "--no-llm" evaluation:

Evaluation Metric| Result
"decision_correct"| 1.00
"reason_code_correct"| 1.00
"db_state_correct"| 1.00
"approved_vs_escalated_correct"| 1.00

Evaluation coverage:

- Total evaluation cases: 15
- Decision, reason-code, and database-state checks: 15 cases
- Approved-versus-escalated binary evaluation: 7 applicable cases
- Binary evaluation result: 7/7 correct

The binary metric applies only to cases whose expected decision is "approved" or "escalated". Rejected, missing-information, invalid-ID, and not-found cases are marked not applicable for this particular metric; they are still assessed by the other evaluation metrics.

The evaluation script saves its results in "eval/results.json" and logs evaluation scores to Langfuse when the connection is available.

Note: The evaluation script resets and reseeds the database before running its test cases. Run it when you are ready to perform evaluation, not while relying on existing application request history.

6. Langfuse Prompt Management

The explanation prompt is maintained in "src/prompts.py" as version "v1" and manually mirrored in Langfuse Prompt Management.

Prompt name: "easyreturn-explain"

Langfuse path: Prompts → easyreturn-explain

7. Evidence and Screenshots

Screenshots and supporting evidence are organized under ""docs/langfuse_traces/"" (docs/langfuse_traces/).

The evidence includes:

- Project structure and README overview.
- Streamlit application and approved, rejected, and escalated examples.
- Local FastMCP server and LangGraph workflow.
- Seeded SQLite database and MCP connection test.
- Langfuse trace overview, trace tree, tool inputs and outputs, and available latency/token information.
- Evaluation terminal output and Langfuse evaluation experiment.
- Individual evaluation item details.
- Before-and-after failure-to-fix evidence.

Failure-to-Fix Evidence

The documented failure concerns order "ORD1007", whose delivery status was "Delivered" but whose delivery date was missing.

The initial implementation incorrectly classified the missing date as "INVALID_DELIVERY_DATE". The policy logic was corrected to identify missing delivery dates separately and escalate them using "MISSING_DELIVERY_DATE".

Supporting evidence:

- "Before-fix terminal output" (docs/langfuse_traces/06_Failure-to-fix evidence/18_BEFORE_FIX_ORD1007.png)
- "Corrected policy code" (docs/langfuse_traces/06_Failure-to-fix evidence/19_FIXED MISSING_DATE_CHECk.png)
- "After-fix terminal output" (docs/langfuse_traces/06_Failure-to-fix evidence/20_AFTER FIX_ORD1007.png)
- "Before-fix Langfuse trace – invalid delivery date" (docs/langfuse_traces/06_Failure-to-fix evidence/21_BEFORE FIX LANGFUSE INVALID_DELIVERY_DATE.png)
- "After-fix Langfuse trace – missing delivery date" (docs/langfuse_traces/06_Failure-to-fix evidence/22_AFTER FIX LANGFUSE_MISSING_DELIVERY_DATEe.png)

Detailed explanation: ""eval/failure_case.md"" (eval/failure_case.md).

8. Repository Structure

EasyReturn-AI/
├── README.md
├── .env.example
├── .gitignore
├── requirements.txt
├── test_mcp.py
├── data/
│   ├── easyreturn.db
│   ├── easyreturn_before_eval.db
│   └── sample_queries.json
├── docs/
│   └── langfuse_traces/
│       ├── 01_Project setup and repository/
│       ├── 02_Working application/
│       ├── 03_MCP and LangGraph architecture/
│       ├── 04_Langfuse Cloud tracing/
│       ├── 05_Evaluation evidence/
│       └── 06_Failure-to-fix evidence/
├── eval/
│   ├── dataset.json
│   ├── run_eval.py
│   ├── failure_case.md
│   └── results.json
└── src/
    ├── config.py
    ├── prompts.py
    ├── database.py
    ├── init_db.py
    ├── policy.py
    ├── app.py
    └── agent/
        ├── graph.py
        └── mcp_server.py

9. Notes

- The SQLite database contains 15 seeded sample orders.
- The evaluation dataset contains 15 test cases.
- Dates in the seeded database are generated relative to the date on which "init_db.py" is executed.
- Running the database initialization or evaluation script resets/reseeds the database and can replace existing request history.
- Langfuse credentials must remain in ".env" and must never be committed to the public repository.

---

Project: EasyReturn AI – E-Commerce Return & Refund Decision Agent
Track: Agent
Model: Ollama "gemma3:4b"