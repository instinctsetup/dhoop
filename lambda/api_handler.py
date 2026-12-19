"""Lambda entry points.

The HTTP API is the same FastAPI app, wrapped by Mangum so API Gateway HTTP
API can call it. The scheduled ingest is in app/ingest.py.
"""

from mangum import Mangum

from app.api import app as fastapi_app

handler = Mangum(fastapi_app, lifespan="off")
