import os 
from typing import Any
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import FieldCondition, Filter , MatchValue
from sentence_transformers import SentenceTransformer
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.integrations.confluence_client import (
    fetch_confluence_page_content as _fetch_page_from_confluence,
    space,
)
from langchain_core.tools import tool
from pydantic import BaseModel, Field

load_dotenv()

QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION")
QDRANT_PATH = os.getenv("QDRANT_PATH")
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME")

_Model : SentenceTransformer | None = None
_Qdrant : QdrantClient | None = None

def _get_embeding_model() -> SentenceTransformer:
    global _Model
    if _Model is None:
        _Model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    return _Model

def _get_qdrant_client() -> QdrantClient:
    global _Qdrant
    if _Qdrant is None:
                _Qdrant = QdrantClient(path=QDRANT_PATH) if QDRANT_PATH else QdrantClient(url=QDRANT_URL)
    return _Qdrant

def search_confluence_docs(query:str,limit:int=5,space_key:str | None=None, score_threshold:float | None=None) -> list[dict[str,Any]]:
    cleaned_query = query.strip()
    if not cleaned_query:
        return []

    target_space = space_key if space_key is not None else space
    model = _get_embeding_model()
    qdrant = _get_qdrant_client()

    query_vector = model.encode([cleaned_query],normalize_embeddings=True,show_progress_bar=False)[0].tolist()

    query_filter = None

    if target_space:
        query_filter = Filter( must = [FieldCondition(key="space_key",match=MatchValue(value=target_space))])

    response = qdrant.query_points(QDRANT_COLLECTION,query=query_vector,query_filter=query_filter,limit=limit,score_threshold=score_threshold,with_payload=True)

    results: list[dict[str,Any]] = []
    for point in response.points:
        payload = point.payload or {}
        results.append({
            "page_id": payload.get("page_id"),
            "title": payload.get("title"),
            "space_key": payload.get("space_key"),
            "version": payload.get("version"),
            "url": payload.get("url"),
            "chunk_index": payload.get("chunk_index"),
            "total_chunks": payload.get("total_chunks"),
            "score": round(float(point.score),4) if point.score is not None else None,
            "text": payload.get("text","")
        })
    return results

def fetch_confluence_page_content(page_id:str,include_html:bool=False) -> dict[str,Any]:
    return _fetch_page_from_confluence(str(page_id),include_html=include_html)

class SearchConfluenceInput(BaseModel):
    query: str = Field(description="Natural language search query or error code to look up in Confluence.")
    limit: int = Field(default=5,ge=1,le=10,description="Maximum number of chunks to return.")

class FetchConfluencePageInput(BaseModel):
    page_id: str = Field(description="The Confluence page ID returned by search_confluence_docs")

@tool("search_confluence_docs",args_schema=SearchConfluenceInput)
def search_confluence_docs_tool(query: str, limit: int = 5) -> list[dict]:
    """Search the internal Confluence knowledge base (runbooks, specs, architecture) and return matching excerpts with source URLs."""
    return search_confluence_docs(query=query,limit=limit)

@tool("fetch_confluence_page_content",args_schema=FetchConfluencePageInput)
def fetch_confluence_page_content_tool(page_id:str) -> dict:
    """Fetch the full text and metadata of a specific Confluence page by its page_id when a search excerpt is not enough."""
    return fetch_confluence_page_content(page_id=page_id)

CONFLUENCE_TOOLS = [
    search_confluence_docs_tool,
    fetch_confluence_page_content_tool
]

print(search_confluence_docs("objectif", limit=3))