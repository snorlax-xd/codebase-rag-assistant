from app.logging_setup import configure_logging

configure_logging()

from fastapi import FastAPI  # noqa: E402
from app.api.repo_api import router as repo_router  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from starlette.middleware.trustedhost import TrustedHostMiddleware  # noqa: E402
from app.security import OriginCheckMiddleware, allowed_hosts, cors_origins  # noqa: E402
from app.errors import UnhandledErrorMiddleware  # noqa: E402
from app.config import get_settings  # noqa: E402

# API docs are off unless explicitly enabled (CM-044): they describe every route to anyone
# who can reach the port.
_DOCS = get_settings().enable_docs
app = FastAPI(
    docs_url="/docs" if _DOCS else None,
    redoc_url="/redoc" if _DOCS else None,
    openapi_url="/openapi.json" if _DOCS else None,
)
app.include_router(repo_router)

# Added first = innermost: unhandled errors become a JSON 500 *inside* CORS (CM-083).
app.add_middleware(UnhandledErrorMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Reject cross-site non-GET requests (foreign Origin) before CORS and the routes.
app.add_middleware(OriginCheckMiddleware, allowed_origins=cors_origins())

# Added last = outermost: reject foreign Host headers (DNS rebinding) before anything else.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts())


@app.get("/")
def root():
    return {"message": "Codebase RAG Backend Running"}