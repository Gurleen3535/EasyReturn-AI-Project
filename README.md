# EasyReturn AI - E-Commerce Return & Refund Decision Agent

**Track:** Agent  |  **Topic:** E-Commerce Return & Refund Decision Agent
**Orchestration pattern:** Gatekeeper / Policy-Routing Graph (LangGraph)
**LLM:** Ollama `gemma3:4b` (num_ctx=8192)  |  **Demo video:** <PASTE GOOGLE DRIVE LINK>

## Problem statement
Customers ask whether an order can be returned. EasyReturn AI reads the order from SQLite,
applies a deterministic return policy, routes the case to auto-approve, auto-reject or
human review, saves a ticket, and explains the result in simple language.
The LLM never decides; it only explains. Missing/uncertain data is always escalated to a human.

## Architecture
extract_order_id -> fetch_order -> check_policy -> auto_approve | auto_reject | human_escalate -> explain
- MCP #1: official `mcp-server-sqlite` (tool used: `read_query`)
- MCP #2: own FastMCP server `src/agent/mcp_server.py` (`verify_return_policy`, `log_ticket_decision`)
- 3 tools in total (limit is 4), `recursion_limit=6`
- Langfuse CallbackHandler with session_id and tags (approved / rejected / escalated)

## Setup and run (Windows, VS Code terminal)
    ollama pull gemma3:4b
    python -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    copy .env.example .env      (then add your Langfuse keys)
    python src/init_db.py
    streamlit run src/app.py

## Evaluation
    python eval/run_eval.py            (with Ollama explanations)
    python eval/run_eval.py --no-llm   (fast)
Results: <PASTE pass rates>. See eval/failure_case.md and docs/langfuse_traces/.

## Langfuse Prompt Management
Prompts in `src/prompts.py` (version v1) are mirrored manually: Langfuse -> Prompts -> New prompt
-> name `easyreturn-explain` -> paste EXPLAIN_SYSTEM_PROMPT.

## Notes
Dates in the seeded DB are relative to the day you run `init_db.py`. Re-run it to reset data.
