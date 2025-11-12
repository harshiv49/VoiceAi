from app.main import app

# AWS Lambda entry point for API Gateway (HTTP) using Mangum
# The FastAPI `app` is exported from `app.main`. Mangum will call this module-level
# object when AWS Lambda runs the function. AWS Lambda handler is `handler.lambda_handler`.

try:
    from mangum import Mangum
    lambda_handler = Mangum(app)
except Exception:
    # Mangum may not be available in some local contexts; expose a placeholder
    lambda_handler = None


# Keep a simple health route here as well (delegates to FastAPI)
@app.get('/')
def read_root():
    return {"status": "ok"}
