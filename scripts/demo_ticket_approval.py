import asyncio
import json

from copilot.approval import (
    TicketApprovalError,
    prepare_ticket,
    submit_ticket,
)
from copilot.llm import load_llm
from copilot.mcp_client import McpConnectionError
from copilot.service import CopilotService


async def main():

    service = CopilotService(load_llm())

    turn = await service.ask(
        "Prepare an incident draft for the active "
        "alarm on Compressor 301. Include historical "
        "tickets, recommended actions and relevant "
        "troubleshooting procedures."
    )

    if turn.response.draft is None:
        print(turn.response.answer_summary)
        print(turn.response.warnings)
        return

    try:
        preview = await prepare_ticket(turn)
        print("Generated priority:", repr(turn.response.draft.priority))

    except (TicketApprovalError, McpConnectionError) as exc:
        print("Unable to prepare ticket:", str(exc))
        return

    print("\nTICKET PREVIEW")
    print(json.dumps(preview.payload, indent=2))

    print("\nAlarm priority scores:")
    print(preview.priority_scores)

    print("\nExisting open tickets:")
    print(preview.existing_ticket_ids)

    print("\nPRECHECK TRACE")
    print(json.dumps(preview.trace, indent=2))

    if preview.existing_ticket_ids:
        print("Existing ticket found. Creation blocked.")
        return

    confirmation = input("\nType YES to create this ticket: ")

    result = await submit_ticket(
        preview,
        confirmed=confirmation == "YES",
    )

    print("\nStatus:", result.status)
    print("Ticket ID:", result.ticket_id)
    print("Message:", result.message)

    print("\nSUBMISSION TRACE")
    print(json.dumps(result.trace, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
