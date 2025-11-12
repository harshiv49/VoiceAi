"""
Ticket Service Layer
Contains all business logic for handling user queries, tickets, and transfers.
All logic moved verbatim from main.py - zero behavioral changes.
"""
import logging
import uuid
import time
from typing import Optional, Tuple

from pynamodb.exceptions import DoesNotExist

from app.config import TWILIO_PHONE_NUMBER, twilio_client
from app.qdrant_client import qdrant_client, qdrant_search
from app.db_models import SupervisorModel, RequestModel, TransferModel

logger = logging.getLogger(__name__)


def _check_system_ready(query: str, caller_id: str, room_name: str) -> bool:
    """Return True when minimal inputs and qdrant components are present.
    
    This mirrors the original check but without transformer since we use OpenAI now.
    """
    return all([query, caller_id, room_name, qdrant_client])


def _search_query(query: str):
    """Perform the Qdrant search using the existing `qdrant_search` helper.
    
    Kept as a single-line wrapper so callers read clearly.
    """
    return qdrant_search(query)


def _find_fresh_supervisor(threshold_seconds: int = 30 * 60) -> Tuple[Optional[str], Optional[str]]:
    """Query DynamoDB for a fresh, ONLINE supervisor using PynamoDB.
    
    Finds supervisors who are:
    1. ONLINE (availability_status = "ONLINE")
    2. Have recent heartbeat (last_heartbeat within 30 minutes)
    3. Sorted by longest idle (oldest last_call_handled_at first)
    
    Returns a tuple (supervisor_id, supervisor_name) or (None, None) when
    no suitable supervisor is found.
    """
    try:
        thirty_minutes_ago = time.time() - threshold_seconds
        
        # Query using PynamoDB GSI - sorts by last_call_handled_at (oldest first = longest idle)
        results = list(
            SupervisorModel.availability_index.query(
                "ONLINE",
                scan_index_forward=True,  # Sort ascending (oldest call handled = longest idle)
                limit=10  # Get top 10 candidates
            )
        )

        # Filter for supervisors with recent heartbeat (active in last 30 minutes)
        fresh_supervisors = [
            s for s in results
            if s.last_heartbeat > thirty_minutes_ago
        ]
        
        if fresh_supervisors:
            # Return the first one (longest idle with recent heartbeat)
            supervisor = fresh_supervisors[0]
            return supervisor.username, supervisor.full_name
        return None, None
    except Exception as e:
        logger.error(f"Failed to query supervisor availability: {e}. Sticking with 'pending' ticket.")
        return None, None


def _create_transfer_log(
    transfer_id: str,
    room_name: str,
    caller_id: str,
    supervisor_id: str,
    current_timestamp: float,
    request_id: str,
):
    """Create a transfer log using PynamoDB."""
    ttl_timestamp = int(time.time()) + (24 * 60 * 60)
    
    transfer = TransferModel(
        transfer_id=transfer_id,
        call_id=room_name,
        customer_phone=caller_id,
        supervisor_username=supervisor_id,
        status="pending_invite",
        created_at=current_timestamp,
        expires_at=current_timestamp + 30,
        TTL=ttl_timestamp,
        associated_request_id=request_id,
    )
    transfer.save()


def _save_request_ticket(
    request_id: str, 
    caller_id: str, 
    query: str, 
    ticket_status: str, 
    current_timestamp: float,
    assigned_supervisor: Optional[str] = None
):
    """Save a request ticket using PynamoDB."""
    request = RequestModel(
        request_id=request_id,
        caller_id=caller_id,
        query_text=query,
        status=ticket_status,
        created_at=current_timestamp,
    )
    if assigned_supervisor:
        request.assigned_to = assigned_supervisor
    request.save()


def handle_user_query_logic(query: str, caller_id: str, room_name: str) -> dict:
    """
    Encapsulate the exact logic originally in /handle-user-query.
    Returns the same dicts and preserves logging and variable names.
    """
    # Exactly the original readiness check.
    if not _check_system_ready(query, caller_id, room_name):
        logger.error("Backend is not fully configured (QDrant/model/room missing or bad request)")
        return {"status": "failure", "reason": "My internal systems are currently offline."}

    logger.info(f"Backend received query: {query} from {caller_id}")

    search_results = _search_query(query)

    if search_results:
        # --- SUCCESS CASE ---
        context = search_results[0].payload["answer"]
        logger.info(f"Found context: {context}")
        return {"status": "success", "context": context}
    else:
        # --- FAILURE CASE (pessimistic logic) ---
        logger.warning(f"No context found for: {query}. Creating ticket first.")

        request_id = str(uuid.uuid4())
        current_timestamp = time.time()
        ticket_status = "pending_resolution"

        supervisor_id = None
        supervisor_name = None
        transfer_id = None

        sup_id, sup_name = _find_fresh_supervisor()
        if sup_id:
            supervisor_id = sup_id
            supervisor_name = sup_name
            ticket_status = "pending_summary"

            transfer_id = str(uuid.uuid4())
            _create_transfer_log(
                transfer_id, room_name, caller_id, supervisor_id, current_timestamp, request_id
            )
            logger.info(f"Created 'Transfers' log {transfer_id} for {supervisor_id}.")
        else:
            logger.warning(
                "Found 0 supervisors who are ONLINE and FRESH. Sticking with 'pending_resolution' ticket."
            )

        _save_request_ticket(request_id, caller_id, query, ticket_status, current_timestamp, supervisor_id)
        logger.info(f"Created request {request_id} with status '{ticket_status}', assigned to: {supervisor_id}")

        if supervisor_id:
            return {
                "status": "transfer_phone_available",
                "reason": f"I couldn't find an answer for that, but my supervisor {supervisor_name} is available right now.",
                "supervisor_id": supervisor_id,
                "supervisor_name": supervisor_name,
                "request_id": request_id,
                "transfer_id": transfer_id,
            }
        else:
            return {
                "status": "failure",
                "reason": "I couldn't find an answer for that.",
                "request_id": request_id,
            }


def decline_transfer_logic(request_id: str, transfer_id: str) -> dict:
    """
    Rollback logic using PynamoDB.
    The agent calls this when the user DECLINES a transfer offer.
    This "rolls back" the transfer that was "pessimistically" created.
    """
    logger.info(f"User declined transfer. Rolling back request {request_id}")

    try:
        # 1. Flip the Requests ticket from 'pending_summary' back to 'pending_resolution'
        request = RequestModel.get(request_id)
        request.status = "pending_resolution"
        request.save()

        # 2. Delete the transfer log
        transfer = TransferModel.get(transfer_id)
        transfer.delete()

        logger.info(f"Rollback complete for request {request_id}.")
        return {"status": "success", "message": "Transfer declined and ticket updated."}
    except DoesNotExist as e:
        logger.error(f"Request or transfer not found: {e}")
        return {"status": "error", "message": "Request or transfer not found"}
    except Exception as e:
        logger.error(f"Error during decline: {e}")
        return {"status": "error", "message": str(e)}


def initiate_phone_transfer_logic(
    supervisor_id: str, caller_id: str, query_text: str, transfer_id: str
) -> dict:
    """
    Initiate transfer logic using PynamoDB.
    1. Send the context SMS to the supervisor.
    2. Update the Transfer log status.
    3. Return the supervisor's phone number to the agent.
    """
    logger.info(f"Attempting to initiate phone transfer to {supervisor_id}")

    try:
        # --- RACE CONDITION CHECK ---
        supervisor = SupervisorModel.get(supervisor_id)
    except DoesNotExist:
        logger.warning(f"Supervisor {supervisor_id} not found.")
        return {"status": "error", "reason": "Supervisor not found."}

    # Check the *30-minute window* again
    thirty_minutes_ago = time.time() - (30 * 60)

    if (
        supervisor.availability_status != "ONLINE"
        or supervisor.last_heartbeat < thirty_minutes_ago
    ):
        logger.warning(f"Race condition: {supervisor_id} is no longer 'ONLINE' or 'FRESH'.")
        return {"status": "error", "reason": "Supervisor is no longer available."}

    supervisor_phone = supervisor.phone_number
    if not supervisor_phone:
        logger.error(f"Supervisor {supervisor_id} has no phone number.")
        return {"status": "error", "reason": "Supervisor has no phone number configured."}

    # --- 1. Send the Context SMS (No longer setting to BUSY) ---
    current_timestamp = time.time()

    # --- 2. Send the Context SMS ---
    sms_body = (
        f"Incoming Call Transfer from: {caller_id}\n\n"
        f'Query: "{query_text}"\n\n'
        f"Connecting you now..."
    )
    logger.info(f"Sending context SMS to supervisor {supervisor_id} at {supervisor_phone}")
    if twilio_client and TWILIO_PHONE_NUMBER:
        message = twilio_client.messages.create(
            body=sms_body, from_=TWILIO_PHONE_NUMBER, to=supervisor_phone
        )
        logger.info(f"Sent context SMS (SID: {message.sid}) to supervisor {supervisor_id}")
    else:
        logger.warning("Twilio not configured. Simulating SMS send to supervisor.")
        logger.info(f"SMS to {supervisor_phone}: {sms_body}")

    # --- 3. Update the Transfer Log status ---
    try:
        transfer = TransferModel.get(transfer_id)
        transfer.status = "initiated"
        transfer.save()
    except DoesNotExist:
        logger.warning(f"Transfer {transfer_id} not found, continuing anyway")

    # --- 4. Return the phone number to the agent ---
    return {"status": "success", "phone_number": supervisor_phone}
