"""Configuration module (Django-style settings-ish).

Loads environment variables once and exposes them as module-level constants.
Keep this small and explicit to avoid heavy dependencies.
"""
from dotenv import load_dotenv
import os
import boto3
from typing import Optional

# Twilio is optional; import only if credentials are provided
try:
    from twilio.rest import Client as TwilioClient  # type: ignore
except Exception:
    TwilioClient = None

# Load .env file if present
load_dotenv()

# Qdrant settings
QDRANT_URL = os.environ.get("QDRANT_URL", "")
QDRANT_API_KEY = os.environ.get("QDRANT_API_KEY", "")
QDRANT_COLLECTION = os.environ.get("QDRANT_COLLECTION", "salon_kb")

# OpenAI settings for embeddings
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
OPENAI_EMBEDDING_MODEL = os.environ.get("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
OPENAI_EMBEDDING_DIMENSIONS = int(os.environ.get("OPENAI_EMBEDDING_DIMENSIONS", "1536"))

# AWS DynamoDB Config - table names
REQUESTS_TABLE_NAME = os.environ.get("REQUESTS_TABLE_NAME", "Requests")
SUPERVISORS_TABLE_NAME = os.environ.get("SUPERVISORS_TABLE_NAME", "Supervisors")
TRANSFERS_TABLE_NAME = os.environ.get("TRANSFERS_TABLE_NAME", "Transfers")

# AWS credentials (optional). Prefer SDK default chain when not provided.
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY")
AWS_REGION = os.environ.get("AWS_REGION", "ap-south-1")


def _create_dynamodb_resource() -> boto3.resources.factory.ServiceResource:
    """Create a boto3 DynamoDB resource using explicit creds if provided,
    otherwise rely on the standard AWS credential provider chain.
    """
    if AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY:
        # This is for local testing with IAM user keys
        return boto3.resource(
            "dynamodb",
            region_name=AWS_REGION,
            aws_access_key_id=AWS_ACCESS_KEY_ID,
            aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
        )
    else:
        # This is for production (e.g., Lambda),
        # letting boto3 use the IAM role
        return boto3.resource("dynamodb", region_name=AWS_REGION)


# Create DynamoDB resource and table objects
dynamodb = _create_dynamodb_resource()
requests_table = dynamodb.Table(REQUESTS_TABLE_NAME)
supervisors_table = dynamodb.Table(SUPERVISORS_TABLE_NAME)
transfers_table = dynamodb.Table(TRANSFERS_TABLE_NAME)



# Backend Api Key
BACKEND_API_KEY = os.environ.get("MY_BACKEND_API_KEY", "")

# JWT / Auth settings
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
JWT_ALGORITHM = os.environ.get("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.environ.get("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

# Twilio Config (optional)
TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN")
TWILIO_PHONE_NUMBER = os.environ.get("TWILIO_PHONE_NUMBER")
twilio_client: Optional[object]
if TwilioClient and TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN:
    twilio_client = TwilioClient(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
else:
    twilio_client = None
