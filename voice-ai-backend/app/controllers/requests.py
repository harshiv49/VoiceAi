import logging
from fastapi import APIRouter, HTTPException, Depends
from app.utils import get_current_supervisor, verify_api_key
from app.models import UserQueryPayload
from app.services import ticket_service
from app.db_models import RequestModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/requests", tags=["requests"])


@router.get("/pending")
async def get_pending_requests(current_supervisor: dict = Depends(get_current_supervisor)):
    """Get only urgent pending_resolution requests using PynamoDB GSI query"""
    try:
        # Query only for pending_resolution (urgent requests that need immediate attention)
        pending_resolution = list(
            RequestModel.status_index.query(
                "pending_resolution",
                scan_index_forward=True
            )
        )
        
        # Convert to dict for JSON serialization
        return [
            {
                "request_id": req.request_id,
                "caller_id": req.caller_id,
                "query_text": req.query_text,
                "status": req.status,
                "created_at": req.created_at,
                "assigned_to": req.assigned_to if hasattr(req, 'assigned_to') else None,
                "resolution_text": req.resolution_text if hasattr(req, 'resolution_text') else None,
                "resolved_by": req.resolved_by if hasattr(req, 'resolved_by') else None,
                "resolved_at": req.resolved_at if hasattr(req, 'resolved_at') else None,
            }
            for req in pending_resolution
        ]
    except Exception as e:
        logger.error(f"Error getting pending requests: {e}")
        raise HTTPException(status_code=500, detail="Could not query pending requests.")


@router.get("/all")
async def get_all_requests(current_supervisor: dict = Depends(get_current_supervisor)):
    """Get all requests using PynamoDB scan - simple and efficient for getting everything"""
    try:
        # Scan the entire table - much simpler than 3 separate GSI queries
        all_requests = list(RequestModel.scan())
        
        # Sort by created_at descending (newest first)
        all_requests.sort(key=lambda x: x.created_at, reverse=True)
        
        return [
            {
                "request_id": req.request_id,
                "caller_id": req.caller_id,
                "query_text": req.query_text,
                "status": req.status,
                "created_at": req.created_at,
                "assigned_to": req.assigned_to if hasattr(req, 'assigned_to') else None,
                "resolution_text": req.resolution_text if hasattr(req, 'resolution_text') else None,
                "resolved_by": req.resolved_by if hasattr(req, 'resolved_by') else None,
                "resolved_at": req.resolved_at if hasattr(req, 'resolved_at') else None,
            }
            for req in all_requests
        ]
    except Exception as e:
        logger.error(f"Error getting all requests: {e}")
        raise HTTPException(status_code=500, detail="Could not scan all requests.")


@router.post("/handle-query")
async def handle_user_query(payload: UserQueryPayload, _api_key: bool = Depends(verify_api_key)):
    """
    The agent calls this to get a system-wide decision:
    - If ready, finds a supervisor, creates transfer log, returns offer.
    - If not ready (no supervisor or no queries in DB), instructs agent to decline.
    
    This endpoint creates a request in the system.
    """
    try:
        result = ticket_service.handle_user_query_logic(
            payload.query_text,
            payload.caller_id,
            payload.room_name
        )
        return result
    except Exception as e:
        logger.error(f"Error in handle-user-query: {e}")
        raise HTTPException(status_code=500, detail=str(e))
