from fastapi import FastAPI
from app.api.repo_api import router as repo_router
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app.security import allowed_hosts, cors_origins

app = FastAPI()
app.include_router(repo_router)


app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Added last = outermost: reject foreign Host headers (DNS rebinding) before anything else.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts())


@app.get("/")
def root():
    return {"message": "Codebase RAG Backend Running"}