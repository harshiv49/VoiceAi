import logging
import httpx
import os
from dotenv import load_dotenv
from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    JobProcess,
    MetricsCollectedEvent,
    RoomInputOptions,
    WorkerOptions,
    cli,
    metrics,
    function_tool,
    RunContext,
)
from livekit.plugins import noise_cancellation, silero, openai


# --- Import the LiveKit SDK objects needed for the SIP call ---
from livekit.rtc import (
    Room,
)
from livekit import api
from livekit.protocol.sip import TransferSIPParticipantRequest

logger = logging.getLogger("agent")
load_dotenv(".env.local")

# --- Backend Client Config ---
API_BACKEND_URL = os.environ.get("API_BACKEND_URL")
AGENT_API_KEY = os.environ.get("MY_BACKEND_API_KEY")
LIVEKIT_SIP_TRUNK_ID = os.environ.get("LIVEKIT_SIP_TRUNK_ID") 
http_client = httpx.AsyncClient()
# ---

class Assistant(Agent):
    def __init__(self, room_name: str, caller_id: str, room: Room) -> None:
        super().__init__(
            # --- THIS IS THE FINAL, "PESSIMISTIC TICKET" PROMPT ---
            instructions="""You are a helpful voice AI assistant for a salon.
            
            **YOUR TASK:**
            Your only job is to answer user questions about the salon. To do this, you MUST use the 'handle_user_query' tool. This tool is your ONLY source of information.
            
            **TOOL USAGE & CALL FLOW:**

            1.  **FIRST TOOL:** When the user asks a question (e.g., "Query A"), you MUST call the `handle_user_query(query=Query A)` tool.
            
            2.  **If `status` is 'success'**:
                - You MUST use the 'context' to answer the user's question.
            
            3.  **If `status` is 'failure'**:
                - This means RAG failed AND no supervisors are available.
                - You MUST state the 'reason' (e.g., "I couldn't find an answer...").
                - Then, you MUST inform the user: "I've created a support ticket, and a supervisor will get back to you shortly."
            
            4.  **If `status` is 'transfer_phone_available'**:
                - This means a supervisor is free for "Query A".
                - You MUST state the 'reason' (e.g., "I couldn't find an answer...").
                - Then, you MUST ask the user: "Would you like me to call [supervisor_name] for you now?"
            
            5.  **IF THE USER SAYS 'YES' to the transfer**:
                - You MUST call the `transfer_to_supervisor_phone` tool with *all* the IDs from the previous tool.
                - If this tool returns an error, inform the user and tell them a ticket was already created.
            
            6.  **IF THE USER SAYS 'NO' to the transfer**:
                - You MUST respect their choice.
                - You MUST then call the `decline_transfer` tool with the 'request_id' and 'transfer_id'.
                - After the tool succeeds, inform the user "No problem. I've created a support ticket for you..."

            7.  **HANDLING BROKEN FLOWS (IMPORTANT):**
                If you have offered a transfer (step 4) and the user ignores this and asks a *new* question ("Query B"), you MUST follow this flow:
                a.  First, call the `decline_transfer` tool for the *original* query ("Query A").
                b.  Then, answer their new question by calling `handle_user_query(query=Query B)`.
            
            **RULES:**
            - NEVER make up answers.
            - ALWAYS use the `handle_user_query` tool *first*.
            - Your responses should be concise and friendly.
            """,
            # --- END OF PROMPT ---
        )
        self.room_name = room_name
        self.caller_id = caller_id
        self.room: Room = room 

    # --- TOOL 1: The main query tool ---
    @function_tool
    async def handle_user_query(self, context: RunContext, query: str):
        """
        Use this tool as your FIRST step to find information about the salon
        (e.g., hours, services) or to check if a supervisor is available.
        """
        logger.info(f"Agent is handling query via backend with: {query}")
        
        # We must now send the room_name so the backend can log it
        payload = {
            "query": query,
            "caller_id": self.caller_id,
            "room_name": self.room_name
        }
        headers = { "x-api-key": AGENT_API_KEY }
        
        try:
            response = await http_client.post(
                f"{API_BACKEND_URL}/api/requests/handle-query", json=payload, headers=headers
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Error in handle_user_query: {e}")
            return {"status": "failure", "reason": "An unknown error occurred."}

    @function_tool
    async def transfer_to_supervisor_phone(self, context: RunContext, supervisor_id: str, request_id: str, transfer_id: str, query_text: str):
        """
        Call this tool ONLY AFTER the user has AGREED to a transfer.
        This tool will send an SMS to the supervisor and then
        bridge them into the call.
        """
        logger.info(f"Agent initiating PHONE transfer to {supervisor_id} for request {request_id}")
        
        if not LIVEKIT_SIP_TRUNK_ID:
            logger.error("LIVEKIT_SIP_TRUNK_ID is not set. Cannot make SIP call.")
            return {"status": "error", "reason": "SIP trunk is not configured."}
            
        payload = {
            "supervisor_id": supervisor_id,
            "request_id": request_id,
            "transfer_id": transfer_id,
            "room_name": self.room_name,
            "caller_id": self.caller_id,
            "query_text": query_text
        }
        headers = { "x-api-key": AGENT_API_KEY }

        try:
            # 1. Call backend to send SMS and get phone number
            response = await http_client.post(
                f"{API_BACKEND_URL}/api/transfers/initiate",
                json=payload,
                headers=headers
            )
            response.raise_for_status()
            data = response.json()
            
            phone_number = data.get("phone_number")
            if data.get("status") != "success" or not phone_number:
                logger.error(f"Backend failed to initiate transfer: {data.get('reason')}")
                return data

            # 2. Find the SIP participant (customer) to transfer
            logger.info(f"Backend sent SMS. Now transferring customer to {phone_number}...")
            
            # Find the SIP participant in the room (the original caller)
            sip_participant_identity = None
            for participant in self.room.remote_participants.values():
                if participant.identity.startswith("sip_"):
                    sip_participant_identity = participant.identity
                    break
            
            if not sip_participant_identity:
                logger.error("Could not find SIP participant (customer) in the room to transfer")
                return {"status": "error", "reason": "Could not find customer in the call"}
            
            # 3. Use LiveKit API to transfer the SIP participant
            async with api.LiveKitAPI() as livekit_api:
                transfer_to = f"tel:{phone_number}"
                
                # Create transfer request
                transfer_request = TransferSIPParticipantRequest(
                    participant_identity=sip_participant_identity,
                    room_name=self.room_name,
                    transfer_to=transfer_to,
                    play_dialtone=False
                )
                
                # Transfer the customer to the supervisor
                await livekit_api.sip.transfer_sip_participant(transfer_request)
                logger.info(f"Successfully transferred participant {sip_participant_identity} to {transfer_to}")
            
            # IMPORTANT: Tell LLM the transfer is complete
            return {
                "status": "success", 
                "message": "Connecting you to the supervisor now."
            }

        except Exception as e:
            logger.error(f"Error in transfer_to_supervisor_phone tool: {e}", exc_info=True)
            return {"status": "error", "reason": f"Failed to make SIP call: {str(e)}"}

    # --- TOOL 3: The *NEW* "Decline" tool ---
    @function_tool
    async def decline_transfer(self, context: RunContext, request_id: str, transfer_id: str):
        """
        Call this tool if the user DECLINES a live transfer offer.
        This will roll back the transfer and convert the ticket to a
        standard 'pending' request.
        
        Args:
            request_id: The 'request_id' from the 'handle_user_query' tool.
            transfer_id: The 'transfer_id' from the 'handle_user_query' tool.
        """
        logger.info(f"User declined transfer. Rolling back request {request_id}")
        
        payload = {
            "request_id": request_id,
            "transfer_id": transfer_id
        }
        headers = { "x-api-key": AGENT_API_KEY }

        try:
            response = await http_client.post(
                f"{API_BACKEND_URL}/api/transfers/decline",
                json=payload,
                headers=headers
            )
            response.raise_for_status()
            data = response.json()
            return data # e.g., {"status": "success"}
        except Exception as e:
            logger.error(f"Error in decline_transfer tool: {e}")
            return {"status": "error", "reason": "Failed to decline the transfer."}


# (The prewarm function is unchanged)
def prewarm(proc: JobProcess):
    logger.info("Pre-warming Silero VAD model...")
    proc.userdata["vad"] = silero.VAD.load()
    logger.info("VAD model loaded.")


async def entrypoint(ctx: JobContext):
    ctx.log_context_fields = {
        "room": ctx.room.name,
        "job_id": ctx.job.id,
    }
    logger.info(f"Agent job starting for room: {ctx.room.name}")
    
    try:
        caller_id = ""
        parts = ctx.room.name.split('_')
        if len(parts) > 1 and parts[1].startswith('+'):
            caller_id = parts[1]
        else:
            raise ValueError(f"Room name {ctx.room.name} doesn't fit 'call-_+123..._id' pattern.")
    except Exception as e:
        logger.error(f"FATAL: Could not parse caller_id from room name: {e}. Agent will fail.")
        caller_id = "unknown"

    session = AgentSession(
        llm=openai.realtime.RealtimeModel(voice="coral"),
    )
    
    usage_collector = metrics.UsageCollector()
    @session.on("metrics_collected")
    def _on_metrics_collected(ev: MetricsCollectedEvent):
        metrics.log_metrics(ev.metrics)
        usage_collector.collect(ev.metrics)
    async def log_usage():
        summary = usage_collector.get_summary()
        logger.info(f"Usage: {summary}")
    ctx.add_shutdown_callback(log_usage)

    # --- THIS IS THE LINE THAT FIXES THE ERROR ---
    # We now correctly pass all 3 required arguments
    agent = Assistant(room_name=ctx.room.name, caller_id=caller_id, room=ctx.room)

    await session.start(
        agent=agent,
        room=ctx.room,
        room_input_options=RoomInputOptions(
            noise_cancellation=noise_cancellation.BVC(),
        ),
    )
    logger.info("Agent session started and joined room.")

    await session.generate_reply(
        instructions=(
            "Greet the user and ask how you can help them with the salon today. You should start by speaking in English."
        )
    )

if __name__ == "__main__":
    logger.info("Starting LiveKit Agent Worker...")
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, prewarm_fnc=prewarm))