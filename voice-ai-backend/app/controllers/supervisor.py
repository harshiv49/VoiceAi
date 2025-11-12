import logging
import uuid
import time
from fastapi import APIRouter, HTTPException, Body, Depends
from qdrant_client import models as q_models
from pynamodb.exceptions import DoesNotExist, PutError
from app.config import TWILIO_PHONE_NUMBER, twilio_client
from app import qdrant_client as qdrant
from app.utils import create_access_token, get_current_supervisor
from app.models import SupervisorCreate, SupervisorLogin
from app.db_models import SupervisorModel, RequestModel

logger = logging.getLogger(__name__)
# No prefix here - it will be added by api_router
router = APIRouter(prefix="/supervisor", tags=["supervisor"])


@router.post("/signup")
async def supervisor_signup(supervisor: SupervisorCreate):
    try:
        # Check if username already exists
        try:
            SupervisorModel.get(supervisor.username)
            raise HTTPException(status_code=400, detail="Username already exists")
        except DoesNotExist:
            pass  # Good, username doesn't exist

        # Create new supervisor
        new_supervisor = SupervisorModel(
            username=supervisor.username,
            full_name=supervisor.full_name,
            phone_number=supervisor.phone_number,
            availability_status="OFFLINE",
            last_heartbeat=0,
            last_call_handled_at=0,
        )
        new_supervisor.set_password(supervisor.password)
        new_supervisor.save()

        logger.info(f"Created new supervisor: {supervisor.username}")
        return {"status": "created", "username": supervisor.username}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in supervisor_signup: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/login")
async def supervisor_login(login_data: SupervisorLogin):
    try:
        # Get supervisor
        try:
            supervisor = SupervisorModel.get(login_data.username)
        except DoesNotExist:
            raise HTTPException(status_code=404, detail="User not found")

        # Verify password
        if not supervisor.check_password(login_data.password):
            raise HTTPException(status_code=401, detail="Incorrect password")

        # Set supervisor online
        supervisor.availability_status = "ONLINE"
        supervisor.save()

        logger.info(f"Supervisor logged in: {login_data.username}")
        token = create_access_token(login_data.username)
        return {"status": "login_success", "username": login_data.username, "token": token}

    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Error in supervisor_login: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/logout")
async def supervisor_logout(current_supervisor: dict = Depends(get_current_supervisor)):
    try:
        username = current_supervisor.get("username")
        if not username:
            raise HTTPException(status_code=400, detail="Invalid token, username not found.")

        # Set supervisor offline
        try:
            supervisor = SupervisorModel.get(username)
            supervisor.availability_status = "OFFLINE"
            supervisor.save()
        except DoesNotExist:
            raise HTTPException(status_code=404, detail="Supervisor not found")

        logger.info(f"Supervisor logged out: {username}")
        return {"status": "logout_success", "username": username}

    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Error in supervisor_logout for user {current_supervisor.get('username', 'N/A')}: {e}")
        raise HTTPException(status_code=500, detail="An unexpected error occurred during logout.")

# Can be refactored 
@router.post("/resolve-request")
async def resolve_request(
    request_data: dict = Body(...),
    current_supervisor: dict = Depends(get_current_supervisor),
):
    """
    Supervisor resolves a pending request; sends SMS and updates QDrant.
    """
    request_id = request_data.get("request_id")
    resolution_text = request_data.get("resolution_text")

    if not all([request_id, resolution_text]):
        raise HTTPException(status_code=400, detail="Missing required fields")

    try:
        # Get request
        try:
            request = RequestModel.get(request_id)
        except DoesNotExist:
            raise HTTPException(status_code=404, detail="Request ID not found")

        caller_id = request.caller_id
        query_text = request.query_text
        previous_status = request.status

        # Only send SMS if this was a pending_resolution request (urgent)
        sms_sid = None
        if previous_status == "pending_resolution":
            if not twilio_client:
                logger.error("Twilio client not configured. Cannot send SMS.")
                raise HTTPException(status_code=500, detail="SMS service is not configured.")

            sms_body = (
                f"Hi from Swagat AI! You recently asked: '{query_text}'\n\n"
                f"Here's the answer: {resolution_text}"
            )

            message = twilio_client.messages.create(
                body=sms_body, from_=TWILIO_PHONE_NUMBER, to=caller_id
            )
            sms_sid = message.sid
            logger.info(f"Sent SMS (SID: {message.sid}) to {caller_id}")
        else:
            logger.info(f"Skipping SMS for {previous_status} request: {request_id}")

        # Update supervisor heartbeat and last_call_handled_at
        current_timestamp = time.time()
        try:
            supervisor = SupervisorModel.get(current_supervisor.get("username"))
            supervisor.last_heartbeat = current_timestamp
            supervisor.last_call_handled_at = current_timestamp  # Track when they handled a call
            supervisor.save()
        except DoesNotExist:
            pass  # Continue even if supervisor update fails

        # Update request status
        request.status = "resolved"
        request.resolution_text = resolution_text
        request.resolved_by = current_supervisor.get("username")
        request.resolved_at = current_timestamp
        request.save()

        # Update QDrant with new knowledge
        new_text = f"Question: {query_text}\nAnswer: {resolution_text}"
        new_vector = qdrant.get_openai_embedding(new_text)

        if new_vector is not None:
            qdrant.qdrant_client.upsert(
                collection_name=qdrant.COLLECTION_NAME,
                points=[
                    q_models.PointStruct(
                        id=str(uuid.uuid4()),
                        vector=new_vector,
                        payload={"question": query_text, "answer": resolution_text, "text": new_text},
                    )
                ],
            )
            logger.info("Successfully updated QDrant.")
        else:
            logger.warning("Failed to get embedding for resolved query")

        return {
            "status": "resolved",
            "sms_sent": previous_status == "pending_resolution",
            "sms_sid": sms_sid
        }

    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Error resolving request: {e}")
        raise HTTPException(status_code=500, detail=str(e))
