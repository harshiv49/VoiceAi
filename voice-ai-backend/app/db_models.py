"""
PynamoDB ORM models for DynamoDB tables.
Provides type-safe, schema-validated access to Supervisors, Requests, and Transfers tables.
"""
from pynamodb.models import Model
from pynamodb.indexes import GlobalSecondaryIndex, AllProjection
from pynamodb.attributes import UnicodeAttribute, NumberAttribute
from app.config import (
    AWS_REGION,
    SUPERVISORS_TABLE_NAME,
    REQUESTS_TABLE_NAME,
    TRANSFERS_TABLE_NAME,
)
from app.utils import get_password_hash, verify_password


# --- GSI for Supervisors Table ---
class AvailabilityIndex(GlobalSecondaryIndex):
    """GSI for querying supervisors by availability_status and last_call_handled_at (longest idle first)"""

    class Meta:
        index_name = "AvailabilityIndex"
        projection = AllProjection()

    # GSI Keys
    availability_status = UnicodeAttribute(hash_key=True)
    last_call_handled_at = NumberAttribute(range_key=True)  # Sort by oldest call handled = longest idle


# --- GSI for Requests Table ---
class StatusAndDateIndex(GlobalSecondaryIndex):
    """GSI for querying requests by status and created_at"""

    class Meta:
        index_name = "StatusAndDateIndex"
        projection = AllProjection()

    # GSI Keys
    status = UnicodeAttribute(hash_key=True)
    created_at = NumberAttribute(range_key=True)


# --- GSI for Transfers Table ---
class StatusAndDateGSI(GlobalSecondaryIndex):
    """GSI for querying transfers by status and created_at"""

    class Meta:
        index_name = "StatusAndDateGSI"
        projection = AllProjection()

    # GSI Keys
    status = UnicodeAttribute(hash_key=True)
    created_at = NumberAttribute(range_key=True)


# --- Table 1: Supervisors Model ---
class SupervisorModel(Model):
    """
    DynamoDB 'Supervisors' table ORM model.
    Provides schema validation and helper methods for supervisor operations.
    """

    class Meta:
        table_name = SUPERVISORS_TABLE_NAME
        region = AWS_REGION

    # --- Schema ---
    username = UnicodeAttribute(hash_key=True)
    hashed_password = UnicodeAttribute()
    full_name = UnicodeAttribute()
    phone_number = UnicodeAttribute()
    availability_status = UnicodeAttribute(default="OFFLINE")
    last_heartbeat = NumberAttribute(default=0)
    last_call_handled_at = NumberAttribute(default=0)
    transfer_preference = UnicodeAttribute(default="phone")
    websocket_id = UnicodeAttribute(null=True)

    # --- GSI ---
    availability_index = AvailabilityIndex()

    # --- Helper methods ---
    def set_password(self, password: str):
        """Hash and set the password"""
        self.hashed_password = get_password_hash(password)

    def check_password(self, password: str) -> bool:
        """Verify password against stored hash"""
        return verify_password(password, self.hashed_password)


# --- Table 2: Requests Model ---
class RequestModel(Model):
    """
    DynamoDB 'Requests' (support tickets) table ORM model.
    """

    class Meta:
        table_name = REQUESTS_TABLE_NAME
        region = AWS_REGION

    # --- Schema ---
    request_id = UnicodeAttribute(hash_key=True)
    caller_id = UnicodeAttribute()
    query_text = UnicodeAttribute()
    status = UnicodeAttribute()  # "pending_resolution", "pending_summary", "resolved"
    created_at = NumberAttribute()

    # --- Nullable attributes ---
    resolution_text = UnicodeAttribute(null=True)
    resolved_by = UnicodeAttribute(null=True)
    resolved_at = NumberAttribute(null=True)
    associated_transfer_id = UnicodeAttribute(null=True)
    assigned_to = UnicodeAttribute(null=True)  # Supervisor assigned to pending_summary tickets

    # --- GSI ---
    status_index = StatusAndDateIndex()


# --- Table 3: Transfers Model ---
class TransferModel(Model):
    """
    DynamoDB 'Transfers' (live call logs) table ORM model.
    """

    class Meta:
        table_name = TRANSFERS_TABLE_NAME
        region = AWS_REGION

    # --- Schema ---
    transfer_id = UnicodeAttribute(hash_key=True)
    call_id = UnicodeAttribute()
    customer_phone = UnicodeAttribute()
    supervisor_username = UnicodeAttribute()
    status = UnicodeAttribute()  # "pending_invite", "initiated", "completed"
    created_at = NumberAttribute()

    # --- Nullable attributes ---
    expires_at = NumberAttribute(null=True)
    associated_request_id = UnicodeAttribute(null=True)

    # --- GSI ---
    status_gsi = StatusAndDateGSI()

    # --- TTL Attribute ---
    TTL = NumberAttribute(null=True)
