import html
import os
import re
import uuid
from typing import Any
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import Distance , PointStruct , VectorParams
from sentence_transformers import SentenceTransformer
from pathlib import Path
import sys
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.integrations.confluence_client import (
    space,
    fetch_confluence_page_content,
    list_confluence_page_ids,
)
load_dotenv()

QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION")
QDRANT_PATH = os.getenv("QDRANT_PATH")  # dossier local (sans serveur) si renseigné
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME")

def storage_to_readable_text(storage_html: str) -> str:
    text = re.sub(r"</?(?:p|div|h[1-6]|li|tr|br|pre|blockquote)[^>]*>","\n",storage_html,flags=re.IGNORECASE)
    text = re.sub(r"</?(?:th|td)[^>]*>"," | ",text,flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>"," ",text)
    text = html.unescape(text)

    lines = [re.sub(r"[ \t]+"," ",line).strip() for line in text.splitlines()]
    non_empty = [line for line in lines if line]
    return "\n".join(non_empty)

def chunk_text(text: str, chunk_size: int =700, overlap : int =120) -> list [str]:
    if not text.strip():
        return []
    if len(text) <= chunk_size:
        return [text]
    chunks: list[str] = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = min(start + chunk_size, text_len)

        if end < text_len:
            window = text[start:end]
            split_pos = max(window.rfind("\n"),window.rfind(". "))
            if split_pos > chunk_size // 2:
                end = start + split_pos + 1
        chunk = text [start:end].strip()
        if chunk :
            chunks.append(chunk)
        if end >= text_len:
            break
        start = max(0,end-overlap)
    return chunks

def ensure_collection(client: QdrantClient,collection_name:str,vector_size:int) -> None:
    if not client.collection_exists(collection_name):
        client.create_collection(collection_name,vectors_config=VectorParams(size=vector_size,distance=Distance.COSINE))

def ingest_confluence_to_qadrant(space_key: str | None = None) -> dict[str , int]:
    target_space = space_key if space_key is not None else space

    model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    sample_vec = model.encode(["warmup"],normalize_embeddings=True)
    vector_size = len(sample_vec[0])

    qdrant = QdrantClient(path=QDRANT_PATH) if QDRANT_PATH else QdrantClient(QDRANT_URL)
    ensure_collection(qdrant,QDRANT_COLLECTION,vector_size)

    page_ids = list_confluence_page_ids(target_space)
    all_chunks: list[dict[str,Any]]=[]

    for page_id in page_ids:
        page = fetch_confluence_page_content(page_id,include_html=True)
        readable_text = storage_to_readable_text(page.get("html",""))
        pieces = chunk_text(readable_text,chunk_size=700,overlap=120)

        page_space_key = page.get("space_key") or target_space
        for idx, piece in enumerate(pieces):
            point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS,f"{page_space_key}:{page['id']}:chunk:{idx}"))
            all_chunks.append(
                {
                    "id": point_id,
                    "text": piece,
                    "payload": {
                        "page_id": str(page["id"]),
                        "title": page["title"],
                        "space_key": page_space_key,
                        "version": page["version"],
                        "url": page["url"],
                        "chunk_index": idx,
                        "total_chunks": len(pieces),
                        "text": piece,
                    },
                }
            )
    if not all_chunks:
        return {"pages": len(page_ids),"chunks":0}

    texts = [item["text"] for item in all_chunks]
    embeddings = model.encode(texts,batch_size=32,normalize_embeddings=True,show_progress_bar=False)

    points = [PointStruct(id=item["id"],vector=vec.tolist(),payload=item["payload"]) for item, vec in zip(all_chunks,embeddings)]
    batch_size = 100
    for i in range(0, len(points),batch_size):
        qdrant.upsert(QDRANT_COLLECTION,points=points[i : i + batch_size])

    return {"pages": len(page_ids), "chunks": len(points)}

if __name__=="__main__":
    stats = ingest_confluence_to_qadrant()
    print(f"Ingestion complete : {stats}")