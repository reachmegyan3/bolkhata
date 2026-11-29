# Entry point for Vercel (Python runtime). Docker uses `uvicorn app.main:app` directly.
from app.main import app  # noqa: F401
