from qdrant_client import QdrantClient
from qdrant_client.models import Distance, FieldCondition, Filter, MatchValue, VectorParams
from qdrant_client.models import PointStruct
import uuid
import os


def _make_client() -> QdrantClient:
    """Qdrant client for the local server (CM-052).

    QDRANT_API_KEY is sent with every request when set (start-all.ps1 sets it). https=False
    is explicit: qdrant-client switches to https whenever an api_key is given, and the
    local server listens on plain http on 127.0.0.1.
    """
    return QdrantClient(
        host=os.getenv("QDRANT_HOST", "localhost"),
        port=int(os.getenv("QDRANT_PORT", "6333")),
        api_key=os.getenv("QDRANT_API_KEY") or None,
        https=False,
    )


client = _make_client()

COLLECTION_NAME = "codebase_chunks"
EMBEDDING_DIM = 3072

def create_collection():
    """Create the collection if it does not exist yet (idempotent; called before indexing)."""
    if not client.collection_exists(COLLECTION_NAME):
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(
                size=EMBEDDING_DIM,
                distance=Distance.COSINE
            )
        )
        return {"status": "created", "collection": COLLECTION_NAME}

    return {"status": "already_exists", "collection": COLLECTION_NAME}


def store_embedding(file_data, embedding):

    client.upsert(
        collection_name=COLLECTION_NAME,

        points=[

            PointStruct(
                id=str(uuid.uuid4()),

                vector=embedding,

                payload={

                    "file_name": file_data["file_name"],
                    "language": file_data["language"],
                    "repo_name": file_data.get("repo_name"),
                    "path": file_data["path"],

                    "content": file_data.get("content", ""),

                    "parsed": file_data.get("parsed", {})
                }
            )
        ]
    )

    return {
        "status": "stored"
    }


def search_similar_chunks(query_embedding, repo_name=None):
    # Nothing has been indexed yet: no results rather than a 404 from Qdrant.
    if not client.collection_exists(COLLECTION_NAME):
        return []

    query_filter = None
    if repo_name:
        query_filter = Filter(
            must=[
                FieldCondition(
                    key="repo_name",
                    match=MatchValue(value=repo_name)
                )
            ]
        )

    search_results = client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_embedding,
        query_filter=query_filter,
        limit=5
    )
    return search_results.points

