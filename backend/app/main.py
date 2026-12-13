from fastapi import FastAPI
from app.api.repo_api import router as repo_router
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app.security import OriginCheckMiddleware, allowed_hosts, cors_origins
from app.errors import UnhandledErrorMiddleware

app = FastAPI()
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