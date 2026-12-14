from qdrant_client import QdrantClient
from qdrant_client.models import Distance, FieldCondition, Filter, FilterSelector, MatchValue, VectorParams
from qdrant_client.models import PointStruct
import hashlib
import uuid

from app.config import get_settings


def _make_client() -> QdrantClient:
    """Qdrant client for the local server (CM-052).

    QDRANT_HOST, QDRANT_PORT and QDRANT_API_KEY come from config.py; the key is sent with
    every request when set (start-all.ps1 sets it). https=False is explicit: qdrant-client
    switches to https whenever an api_key is given, and the local server listens on plain
    http on 127.0.0.1.
    """
    settings = get_settings()
    return QdrantClient(
        host=settings.qdrant_host,
        port=settings.qdrant_port,
        api_key=settings.qdrant_api_key,
        https=False,
    )


client = _make_client()

# QDRANT_COLLECTION, fixed for the life of the process (the test harness swaps it).
COLLECTION_NAME = get_settings().qdrant_collection

def create_collection():
    """Create the collection if it does not exist yet (idempotent; called before indexing)."""
    if not client.collection_exists(COLLECTION_NAME):
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(
                size=get_settings().embedding_dim,
                distance=Distance.COSINE
            )
        )
        return {"status": "created", "collection": COLLECTION_NAME}

    return {"status": "already_exists", "collection": COLLECTION_NAME}


# Fixed namespace: the same repo/path/position/content always gives the same point id (CM-012).
_POINT_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "codemind:qdrant-points")


def point_id(repo: str, path: str, position: int, content: str) -> str:
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]
    return str(uuid.uuid5(_POINT_NAMESPACE, f"{repo}\x00{path}\x00{position}\x00{digest}"))


def delete_repo_points(repo: str) -> None:
    """Remove every point of one repository (before it is indexed again, CM-012)."""
    if not client.collection_exists(COLLECTION_NAME):
        return
    client.delete(
        collection_name=COLLECTION_NAME,
        points_selector=FilterSelector(
            filter=Filter(must=[FieldCondition(key="repo_name", match=MatchValue(value=repo))])
        ),
        wait=True,
    )


def store_embedding(file_data, embedding, point_id=None):

    client.upsert(
        collection_name=COLLECTION_NAME,

        points=[

            PointStruct(
                id=point_id or str(uuid.uuid4()),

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

    settings = get_settings()
    limit = max(1, settings.search_limit)
    threshold = settings.search_score_threshold or None
    # Over-fetch so de-duplication cannot leave fewer than `limit` results (CM-035).
    search_results = client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_embedding,
        query_filter=query_filter,
        limit=limit * 2,
        score_threshold=threshold,
    )
    unique, seen = [], set()
    for point in search_results.points:  # Qdrant returns them best first
        payload = point.payload or {}
        key = (payload.get("path"), payload.get("content"))
        if key in seen or (threshold is not None and point.score < threshold):
            continue
        seen.add(key)
        unique.append(point)
    return unique[:limit]

