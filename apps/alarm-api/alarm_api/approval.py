from fastapi import HTTPException

from alarm_api.ticket_store import request_fingerprint


def validate_approval(
    *,
    confirmed: bool,
    draft_hash: str,
    operation: str,
    payload: dict[str, object],
) -> None:

    if not confirmed:
        raise HTTPException(
            status_code=403,
            detail="Explicit user approval is required",
        )

    expected_hash = request_fingerprint(
        operation,
        payload,
    )

    if draft_hash != expected_hash:
        raise HTTPException(
            status_code=409,
            detail="Draft has changed. Approval is required again",
        )
