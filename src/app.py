# This file implements the Streamlit user interface for interacting with the EasyReturn AI agent.
import traceback
import asyncio
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from src.agent.graph import run_return_agent
from src.config import OLLAMA_MODEL, langfuse_enabled
from src.database import (get_all_orders, get_all_requests, get_pending_reviews,
                          review_request)

st.set_page_config(page_title="EasyReturn AI", page_icon="📦")
st.title("📦 EasyReturn AI")
st.caption("E-commerce return & refund decision agent")

# One session id per browser session. Langfuse groups all messages under it.
if "session_id" not in st.session_state:
    st.session_state.session_id = "session-" + uuid.uuid4().hex[:8]
if "messages" not in st.session_state:
    st.session_state.messages = []

# Sidebar
page = st.sidebar.radio("Go to", ["Customer Chat", "Human Review Queue",
                                  "Request History", "Sample Orders"])
st.sidebar.write("Model: " + OLLAMA_MODEL)
st.sidebar.write("Session: " + st.session_state.session_id)
if langfuse_enabled():
    st.sidebar.success("Langfuse tracing: ON")
else:
    st.sidebar.warning("Langfuse tracing: OFF (add keys to .env)")
use_llm = st.sidebar.checkbox("Use Ollama for explanations", value=True)


if page == "Customer Chat":
    st.write("Tell me which order you want to return, e.g. *'I want to return ORD1001'*.")

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    user_text = st.chat_input("Type your return request...")
    if user_text:
        st.session_state.messages.append({"role": "user", "content": user_text})
        with st.chat_message("user"):
            st.markdown(user_text)

        with st.chat_message("assistant"):
            with st.spinner("Checking your order..."):
                try:
                    result = asyncio.run(
                        run_return_agent(user_text, st.session_state.session_id, use_llm))
                    reply = result["explanation"]
                    st.markdown(reply)
                    st.caption("Decision: " + result["decision"]
                               + " | Reason code: " + str(result["reason_code"])
                               + " | Ticket: " + str(result["ticket_id"]))
                    if result["policy_result"]:
                        with st.expander("Technical details"):
                            st.json(result["policy_result"])
                except Exception as error:
                    reply = "Sorry, I could not process that."
                    st.error(reply)

                    st.error("Detailed error information:")
                    st.code(traceback.format_exc())


        st.session_state.messages.append({"role": "assistant", "content": reply})

elif page == "Human Review Queue":
    st.subheader("Requests waiting for a human decision")
    pending = get_pending_reviews()
    if len(pending) == 0:
        st.info("No pending requests.")
    for row in pending:
        ticket_id = row["ticket_id"]
        with st.container(border=True):
            st.write("**Ticket #" + str(ticket_id) + "** - Order " + row["order_id"]
                     + " - " + row["reason_code"])
            st.write(row["explanation"])
            note = st.text_input("Reviewer note", key="note_" + str(ticket_id))
            left, right = st.columns(2)
            if left.button("Approve return", key="approve_" + str(ticket_id)):
                review_request(ticket_id, True, note)
                st.rerun()
            if right.button("Reject return", key="reject_" + str(ticket_id)):
                review_request(ticket_id, False, note)
                st.rerun()

elif page == "Request History":
    st.subheader("All saved return requests")
    st.dataframe(get_all_requests(), width="stretch")

else:
    st.subheader("Sample orders in the database")
    st.dataframe(get_all_orders(), width="stretch")
