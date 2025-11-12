from pydantic import BaseModel, Field, validator
import re

class SupervisorCreate(BaseModel):
    """Payload for creating a new supervisor."""
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=6, max_length=100)
    full_name: str = Field(..., min_length=1, max_length=100)
    phone_number: str = Field(..., min_length=10, max_length=15)
    
    @validator('phone_number')
    def validate_phone_number(cls, v):
        # Remove spaces and dashes for validation
        cleaned = re.sub(r'[\s-]', '', v)
        
        # Check if it starts with + (international format)
        if cleaned.startswith('+'):
            # Remove the + and check if remaining are digits
            number_part = cleaned[1:]
            if not number_part.isdigit():
                raise ValueError('Phone number must be in E.164 format (e.g., +15551234567)')
            if len(number_part) < 10 or len(number_part) > 14:
                raise ValueError('Phone number must be 10-14 digits after country code')
        else:
            # For numbers without +, check if all digits and proper length
            if not cleaned.isdigit():
                raise ValueError('Phone number must be in E.164 format (e.g., +15551234567)')
            if len(cleaned) < 10 or len(cleaned) > 15:
                raise ValueError('Phone number must be 10-15 digits')
        
        return v
    
    @validator('password')
    def validate_password(cls, v):
        if len(v) < 6:
            raise ValueError('Password must be at least 6 characters long')
        if len(v) > 100:
            raise ValueError('Password must be less than 100 characters long')
        # Note: bcrypt automatically truncates at 72 bytes in utils.py
        return v

class SupervisorLogin(BaseModel):
    """Payload for a supervisor to log in."""
    username: str
    password: str

class UserQueryPayload(BaseModel):
    """
    Payload sent from the agent to handle a user query.
    This is sent to the /api/agent/handle-user-query endpoint.
    """
    query_text: str = Field(..., alias="query")
    caller_id: str
    room_name: str

    class Config:
        populate_by_name = True  # Allow both 'query_text' and 'query' as field names

class PhoneTransferPayload(BaseModel):
    """
    The payload sent from the agent's 'transfer_to_supervisor_phone' tool.
    This is sent to the /api/initiate-phone-transfer endpoint.
    """
    supervisor_id: str
    request_id: str
    transfer_id: str
    room_name: str
    caller_id: str
    query_text: str

class DeclineTransferPayload(BaseModel):
    """
    The payload sent from the agent's 'decline_transfer' tool.
    This is sent to the /api/decline-transfer endpoint.
    """
    request_id: str
    transfer_id: str