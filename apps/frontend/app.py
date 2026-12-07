import asyncio

import streamlit as st
from copilot.approval import (
    TicketApprovalError,
    prepare_ticket,
    submit_ticket,
)
from copilot.llm import load_llm
from copilot.mcp_client import (
    McpConnectionError,
    open_mcp_client,
)
from copilot.service import CopilotService, CopilotTurn

st.set_page_config(
    page_title="Incident Enrichment Copilot",
    page_icon="🛠️",
    layout="wide",
)


# ----------------------------------
# SESSION STATE
# ----------------------------------


def initialize_session():

    if "service" not in st.session_state:
        st.session_state.service = CopilotService(load_llm())

    defaults = {
        "turns": [],
        "tools": [],
        "preview": None,
        "editing": False,
        "submission": None,
        "audit": [],
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


# ----------------------------------
# MCP TOOL DISCOVERY
# ----------------------------------


async def discover_tools():

    async with open_mcp_client() as client:
        read_only_names = {tool.name for tool in client.available_tools()}

        return [
            {
                "name": tool.name,
                "description": tool.description,
                "schema": tool.inputSchema,
                "access": ("Read-only" if tool.name in read_only_names else "Restricted"),
            }
            for tool in client.tools.values()
        ]


# ----------------------------------
# SIMILAR HISTORICAL TICKETS
# ----------------------------------


def render_similar_tickets(turn: CopilotTurn):

    historical = {}
    open_tickets = {}

    for observation in turn.investigation.observations:
        if not observation.get("success"):
            continue

        tool = observation.get("tool")
        data = observation.get("data") or {}

        if tool == "search_historical_tickets":
            target = historical

        elif tool == "search_open_tickets":
            target = open_tickets

        else:
            continue

        for ticket in data.get("data", []):
            target[ticket["ticket_id"]] = {
                "Ticket ID": ticket["ticket_id"],
                "Description": ticket.get("short_description"),
                "Priority": ticket.get("priority"),
                "Status": ticket.get("status"),
                "Asset": ticket.get("asset_id"),
                "Resolution": ticket.get("resolution_notes"),
            }

    with st.expander(f"Similar historical tickets ({len(historical)})"):
        if historical:
            st.dataframe(
                list(historical.values()),
                hide_index=True,
            )

        else:
            st.info("No historical ticket records retrieved.")

    with st.expander(f"Open and linked tickets ({len(open_tickets)})"):
        if open_tickets:
            st.dataframe(
                list(open_tickets.values()),
                hide_index=True,
            )

        else:
            st.info(
                "No open ticket records in this investigation. "
                "Ticket availability is checked before approval."
            )


# ----------------------------------
# STRUCTURED COPILOT RESPONSE
# ----------------------------------


def render_response(turn: CopilotTurn):

    response = turn.response
    investigation = turn.investigation

    st.text(response.answer_summary)

    if response.findings:
        st.subheader("Findings")

        for finding in response.findings:
            st.text(f"• {finding}")

    if response.recommended_actions:
        st.subheader("Recommended actions")

        for action in response.recommended_actions:
            st.text(f"• {action}")

    for warning in response.warnings:
        st.warning(warning)

    if response.missing_info:
        st.subheader("Missing information")

        for item in response.missing_info:
            st.text(item)

    if response.needs_user_input:
        st.info(response.needs_user_input)

    if investigation.status == "partial":
        st.warning("Investigation is incomplete. Review the available evidence.")

    if investigation.status == "failed":
        st.error("Investigation failed.")

    if response.draft is not None:
        with st.expander("Structured incident draft"):
            st.json(response.draft.model_dump(mode="json"))

    render_similar_tickets(turn)

    # Evidence and citations.
    with st.expander(f"Evidence and citations ({len(response.citations)})"):
        if not response.citations:
            st.info("No supporting evidence available.")

        for citation in response.citations:
            st.text(f"[{citation.n}] {citation.source}")

            st.caption(f"{citation.kind} | {citation.section or 'General'}")

            if citation.score is not None:
                st.caption(f"Retrieval score: {citation.score:.3f}")

            st.text(citation.passage)
            st.divider()

    # MCP execution details.
    with st.expander(f"MCP execution trace ({len(investigation.trace)})"):
        st.caption(f"Trace ID: {investigation.trace_id}")

        st.text(f"Status: {investigation.status}")

        if investigation.trace:
            st.dataframe(
                investigation.trace,
                hide_index=True,
            )

        else:
            st.info("No MCP calls recorded.")

    # RAG retrieval details.
    with st.expander(f"RAG retrieval ({len(investigation.rag_chunks)})"):
        if investigation.rag_chunks:
            st.dataframe(
                [
                    {
                        "Document": chunk.metadata["source"],
                        "Section": chunk.metadata["section"],
                        "Score": round(chunk.score, 4),
                        "Chunk ID": chunk.chunk_id,
                    }
                    for chunk in investigation.rag_chunks
                ],
                hide_index=True,
            )

        else:
            st.info("No document chunks retrieved.")

        retrieval_actions = [
            observation
            for observation in investigation.observations
            if observation.get("action") == "retrieve_documents"
        ]

        if retrieval_actions:
            st.json(retrieval_actions)


# ----------------------------------
# APPROVAL AUDIT
# ----------------------------------


def record_audit(action, status, trace):

    st.session_state.audit.append(
        {
            "action": action,
            "status": status,
            "trace": trace,
        }
    )


# ----------------------------------
# TICKET PREVIEW AND APPROVAL
# ----------------------------------


def render_ticket_approval(turn: CopilotTurn):

    draft = turn.response.draft

    if draft is None:
        return

    st.divider()
    st.header("Incident ticket review")

    st.caption("Review the ticket before approving creation in the simulated ticketing system.")

    st.text(f"Asset: {draft.asset_name}")
    st.text(f"Asset ID: {draft.asset_id}")
    st.text(f"Site: {draft.site}")
    st.text(f"Alarm IDs: {', '.join(draft.alarm_ids)}")

    st.text(f"Likely cause: {draft.likely_cause}")

    submission = st.session_state.submission

    if submission is not None:
        if submission.status == "created":
            st.success(f"Ticket created: {submission.ticket_id}")

            return

        if submission.status == "existing":
            st.warning(f"Existing ticket: {submission.ticket_id}")

            return

        if submission.status == "cancelled":
            st.info("Ticket creation cancelled.")
            return

        if submission.status == "failed":
            st.error(submission.message)

            st.info("Check existing tickets before retrying. The original preview is retained.")

    # Prepare initial preview.
    if st.session_state.preview is None:
        if st.button(
            "Prepare ticket preview",
            key="prepare_preview",
        ):
            try:
                with st.spinner("Checking existing tickets and priority..."):
                    preview = asyncio.run(prepare_ticket(turn))

                st.session_state.preview = preview

                record_audit(
                    "prepare_ticket",
                    "success",
                    preview.trace,
                )

                st.rerun()

            except (
                TicketApprovalError,
                McpConnectionError,
            ) as exc:
                st.error(str(exc))

            except Exception:
                st.error("Unable to prepare the ticket preview.")

        return

    preview = st.session_state.preview
    payload = preview.payload

    # Edit draft fields before final approval.
    if st.session_state.editing:
        with st.form("edit_ticket_form"):
            title = st.text_input(
                "Short description",
                value=payload["short_description"],
                max_chars=200,
            )

            priorities = ["P1", "P2", "P3", "P4"]

            priority = st.selectbox(
                "Ticket priority",
                priorities,
                index=priorities.index(payload["priority"]),
            )

            description = st.text_area(
                "Ticket description",
                value=payload["description"],
                height=300,
            )

            review = st.form_submit_button("Review updated ticket")

        if review:
            try:
                with st.spinner("Validating updated ticket..."):
                    updated_preview = asyncio.run(
                        prepare_ticket(
                            turn,
                            title=title,
                            description=description,
                            priority=priority,
                        )
                    )

                st.session_state.preview = updated_preview
                st.session_state.editing = False

                record_audit(
                    "update_preview",
                    "success",
                    updated_preview.trace,
                )

                st.rerun()

            except (
                TicketApprovalError,
                McpConnectionError,
            ) as exc:
                st.error(str(exc))

            except Exception:
                st.error("Unable to validate the edited ticket.")

        if st.button("Discard edits"):
            st.session_state.editing = False
            st.rerun()

        return

    # Show the exact reviewed payload.
    st.subheader("Final ticket preview")

    st.text(f"Title: {payload['short_description']}")

    st.text(f"Proposed priority: {payload['priority']}")

    st.text(payload["description"])

    st.caption("Alarm priority scores")

    st.json(preview.priority_scores)

    with st.expander("Ticket preparation trace"):
        st.dataframe(
            preview.trace,
            hide_index=True,
        )

    # Block creation when existing tickets are found.
    if preview.existing_ticket_ids:
        st.warning("An open ticket already exists. Duplicate creation is blocked.")

        for ticket_id in preview.existing_ticket_ids:
            st.text(ticket_id)

        return

    if submission is None:
        if st.button("Edit ticket fields"):
            st.session_state.editing = True
            st.rerun()

    # Confirmation is separate from editable fields.
    confirmed = st.checkbox(
        "I have reviewed the displayed ticket and approve its creation.",
        key=f"confirm_{preview.idempotency_key}",
    )

    create_col, cancel_col = st.columns(2)

    with create_col:
        create_clicked = st.button(
            "Create ticket via MCP",
            disabled=not confirmed,
            type="primary",
        )

    with cancel_col:
        cancel_clicked = st.button("Cancel ticket creation")

    if create_clicked and confirmed:
        try:
            with st.spinner("Submitting approved ticket..."):
                result = asyncio.run(
                    submit_ticket(
                        preview,
                        confirmed=True,
                    )
                )

            st.session_state.submission = result

            record_audit(
                "submit_ticket",
                result.status,
                result.trace,
            )

            st.rerun()

        except Exception:
            st.error("Unable to verify submission outcome. Check existing tickets before retrying.")

    if cancel_clicked:
        result = asyncio.run(
            submit_ticket(
                preview,
                confirmed=False,
            )
        )

        st.session_state.submission = result

        record_audit(
            "cancel_ticket",
            result.status,
            result.trace,
        )

        st.rerun()


# ----------------------------------
# MAIN APPLICATION
# ----------------------------------


def main():

    st.title("Incident & Ticket Enrichment Copilot")

    st.caption("MCP-based alarm investigation, historical tickets and document RAG")

    try:
        initialize_session()

    except Exception:
        st.error("Unable to initialize the Copilot. Check your environment configuration.")

        st.stop()

    # Sidebar controls and tool discovery.
    with st.sidebar:
        st.header("Investigation workspace")

        if st.button("New conversation"):
            st.session_state.service.clear_history()

            st.session_state.turns = []
            st.session_state.preview = None
            st.session_state.submission = None
            st.session_state.editing = False

            st.rerun()

        st.divider()
        st.subheader("MCP tool discovery")

        if st.button("Discover MCP tools"):
            try:
                with st.spinner("Connecting to MCP server..."):
                    st.session_state.tools = asyncio.run(discover_tools())

            except Exception:
                st.session_state.tools = []

                st.error("MCP server unavailable.")

        tools = st.session_state.tools

        if tools:
            st.success(f"{len(tools)} tools discovered")

            for tool in tools:
                with st.expander(tool["name"]):
                    st.caption(tool["access"])

                    st.text(tool["description"] or "No description")

                    st.json(tool["schema"])

        else:
            st.info("Discover tools to inspect their schemas.")

        st.divider()

        with st.expander("Example questions"):
            st.text("Prepare an incident for the highest-priority active alarm in EastRefinery.")

            st.text("Find similar historical tickets for Compressor 301.")

            st.text("Show open tickets linked to correlated assets.")

    # Empty conversation state.
    if not st.session_state.turns:
        st.info("Enter an alarm investigation question to begin.")

    # Display previous conversation turns.
    for turn in st.session_state.turns:
        with st.chat_message("user"):
            st.text(turn.investigation.question)

        with st.chat_message("assistant"):
            render_response(turn)

    # Only the latest draft can enter the approval workflow.
    if st.session_state.turns:
        latest_turn = st.session_state.turns[-1]

        render_ticket_approval(latest_turn)

    # Audit trail retained across conversations in this session.
    with st.expander("Ticket approval audit trail"):
        if st.session_state.audit:
            st.json(st.session_state.audit)

        else:
            st.info("No ticket approval activity recorded.")

    # Handle new natural-language input.
    question = st.chat_input("Ask about alarms, assets, tickets or procedures...")

    if question and question.strip():
        try:
            with st.spinner("Investigating alarms and retrieving evidence..."):
                turn = asyncio.run(st.session_state.service.ask(question.strip()))

            st.session_state.turns.append(turn)

            st.session_state.preview = None
            st.session_state.submission = None
            st.session_state.editing = False

            st.rerun()

        except Exception:
            st.error(
                "Investigation could not be completed. "
                "Check service connectivity and configuration."
            )


if __name__ == "__main__":
    main()
