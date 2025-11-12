"""
Transfer-related endpoints that handle phone transfer operations.
These endpoints are called by the LiveKit voice agent.
"""
import logging
from fastapi import APIRouter, HTTPException, Depends
from pynamodb.exceptions import DoesNotExist
from app.utils import verify_api_key
from app.models import DeclineTransferPayload, PhoneTransferPayload
from app.services import ticket_service
from app.db_models import SupervisorModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/transfers", tags=["transfers"])


@router.post("/decline")
async def decline_transfer(payload: DeclineTransferPayload, _api_key: bool = Depends(verify_api_key)):
    """
    The agent calls this when the user DECLINES a transfer offer.
    This "rolls back" the transfer that was "pessimistically" created.
    """
    try:
        return ticket_service.decline_transfer_logic(payload.request_id, payload.transfer_id)
    except Exception as e:
        logger.error(f"Error during transfer decline: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/initiate")
async def initiate_phone_transfer(payload: PhoneTransferPayload, _api_key: bool = Depends(verify_api_key)):
    """
    1. Send the context SMS to the supervisor.
    2. Set the supervisor to "BUSY".
    3. Update the Transfer log status.
    4. Return the supervisor's phone number to the agent.
    """
    try:
        result = ticket_service.initiate_phone_transfer_logic(
            payload.supervisor_id,
            payload.caller_id,
            payload.query_text,
            payload.transfer_id
        )
        # If error status, rollback supervisor to ONLINE using PynamoDB
        if result.get("status") == "error":
            try:
                supervisor = SupervisorModel.get(payload.supervisor_id)
                supervisor.availability_status = "ONLINE"
                supervisor.save()
            except DoesNotExist:
                logger.error(f"Failed to rollback: supervisor {payload.supervisor_id} not found")
            except Exception as rollback_error:
                logger.error(f"Failed to rollback supervisor status: {rollback_error}")
        return result
    except Exception as e:
        logger.error(f"Error during phone transfer initiation: {e}")
        # Rollback: Set supervisor back to ONLINE
        try:
            supervisor = SupervisorModel.get(payload.supervisor_id)
            supervisor.availability_status = "ONLINE"
            supervisor.save()
        except DoesNotExist:
            logger.error(f"Failed to rollback: supervisor {payload.supervisor_id} not found")
        except Exception as rollback_error:
            logger.error(f"Failed to rollback supervisor status: {rollback_error}")
        return {"status": "error", "reason": f"An unexpected server error occurred: {e}"}
