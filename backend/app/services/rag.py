import json
import logging
from pathlib import Path
from ..config import settings

try:
    import faiss
    import numpy as np
    from fastembed import TextEmbedding
    HAS_RAG = True
except ImportError:
    HAS_RAG = False

logger = logging.getLogger(__name__)
_embedder = None

def get_embedder():
    global _embedder
    if not HAS_RAG:
        return None
    if _embedder is None:
        try:
            _embedder = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")
        except Exception as e:
            logger.error(f"Failed to load fastembed: {e}")
            return None
    return _embedder

def build_index(dataset_id: int, columns: list[dict], glossary_terms: list[dict]):
    """Builds a FAISS index from column metadata and glossary terms."""
    docs = []
    for c in columns:
        desc = c.get("description") or ""
        ex = " ".join(c.get("examples", []))
        docs.append(f"Column: {c['name']} (Label: {c['label']}) | Type: {c['type']} | Desc: {desc} | Examples: {ex}")
    for g in glossary_terms:
        docs.append(f"Glossary: {g['term']} | Definition: {g['definition']}")

    faiss_dir = settings.data_dir / "faiss"
    faiss_dir.mkdir(parents=True, exist_ok=True)
    meta_path = faiss_dir / f"{dataset_id}.json"
    
    with open(meta_path, "w") as f:
        json.dump(docs, f)

    if not HAS_RAG:
        return

    embedder = get_embedder()
    if not embedder:
        return

    try:
        embeddings = list(embedder.embed(docs))
        embeddings_np = np.array(embeddings).astype("float32")
        
        index = faiss.IndexFlatL2(embeddings_np.shape[1])
        index.add(embeddings_np)
        faiss.write_index(index, str(faiss_dir / f"{dataset_id}.index"))
    except Exception as e:
        logger.error(f"FAISS index build failed: {e}")

def search(dataset_id: int, question: str, k: int = 8) -> list[str]:
    """Searches the dataset's schema and glossary for relevant context."""
    faiss_dir = settings.data_dir / "faiss"
    index_path = faiss_dir / f"{dataset_id}.index"
    meta_path = faiss_dir / f"{dataset_id}.json"

    if not meta_path.exists():
        return []

    with open(meta_path, "r") as f:
        docs = json.load(f)

    # Try FAISS vector search
    if HAS_RAG and index_path.exists():
        try:
            index = faiss.read_index(str(index_path))
            embedder = get_embedder()
            if embedder:
                q_emb = list(embedder.embed([question]))[0]
                q_emb_np = np.array([q_emb]).astype("float32")
                distances, indices = index.search(q_emb_np, min(k, len(docs)))
                return [docs[i] for i in indices[0] if i < len(docs)]
        except Exception as e:
            logger.warning(f"FAISS search failed, using keyword fallback. {e}")

    # Keyword fallback
    q_words = set(question.lower().split())
    scored = []
    for doc in docs:
        score = sum(1 for w in q_words if w in doc.lower())
        if score > 0:
            scored.append((score, doc))
    
    scored.sort(key=lambda x: x[0], reverse=True)
    return [d for _, d in scored[:k]]