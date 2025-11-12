"""Qdrant-related initialization and helpers.

This module encapsulates Qdrant client creation, OpenAI embeddings,
and the `load_initial_data` function that seeds the collection.
"""
import logging
from typing import List, Optional
import openai
import hashlib
import pickle
import os
from pathlib import Path

from qdrant_client import QdrantClient, models

from . import config

logger = logging.getLogger(__name__)


# Initialize OpenAI client
openai.api_key = config.OPENAI_API_KEY

# OpenAI embedding model and dimensions
EMBEDDING_MODEL = config.OPENAI_EMBEDDING_MODEL
EMBEDDING_DIMENSIONS = config.OPENAI_EMBEDDING_DIMENSIONS

# Embedding cache directory (configurable via env var for production)
CACHE_DIR = Path(os.environ.get("EMBEDDING_CACHE_DIR", ".embedding_cache"))
CACHE_DIR.mkdir(exist_ok=True)
logger.info(f"Embedding cache directory: {CACHE_DIR.absolute()}")


# Initialize Qdrant client (may be None if not configured)
def create_qdrant_client() -> Optional[QdrantClient]:
    if not config.QDRANT_URL:
        logger.info("QDRANT_URL not set; skipping Qdrant initialization")
        return None
    try:
        client = QdrantClient(url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY)
        logger.info("Connected to Qdrant")
        return client
    except Exception as e:
        logger.error(f"Failed to connect to QDrant Cloud: {e}")
        return None


def get_openai_embedding(text: str, use_cache: bool = True) -> Optional[List[float]]:
    """Get embedding from OpenAI API with caching support
    
    Args:
        text: Text to embed
        use_cache: If True, check cache before calling API and save result to cache
    
    Returns:
        List of floats representing the embedding, or None on error
    """
    if use_cache:
        # Create cache key from text hash
        cache_key = hashlib.md5(f"{EMBEDDING_MODEL}:{text}".encode()).hexdigest()
        cache_file = CACHE_DIR / f"{cache_key}.pkl"
        
        # Check cache first
        if cache_file.exists():
            try:
                with open(cache_file, "rb") as f:
                    return pickle.load(f)
            except Exception as e:
                logger.warning(f"Failed to load cached embedding: {e}")
    
    # Call OpenAI API
    try:
        response = openai.embeddings.create(
            model=EMBEDDING_MODEL,
            input=text
        )
        embedding = response.data[0].embedding
        
        # Save to cache if enabled
        if use_cache:
            try:
                with open(cache_file, "wb") as f:
                    pickle.dump(embedding, f)
            except Exception as e:
                logger.warning(f"Failed to cache embedding: {e}")
        
        return embedding
    except Exception as e:
        logger.error(f"Failed to get OpenAI embedding: {e}")
        return None


def get_openai_embeddings_batch(texts: List[str], use_cache: bool = True) -> List[Optional[List[float]]]:
    """Get embeddings for multiple texts efficiently using batch API and caching
    
    Args:
        texts: List of texts to embed
        use_cache: If True, use cache for already-embedded texts
    
    Returns:
        List of embeddings (or None for failed embeddings)
    """
    results = [None] * len(texts)
    texts_to_embed = []
    indices_to_embed = []
    
    # Check cache first if enabled
    if use_cache:
        for i, text in enumerate(texts):
            cache_key = hashlib.md5(f"{EMBEDDING_MODEL}:{text}".encode()).hexdigest()
            cache_file = CACHE_DIR / f"{cache_key}.pkl"
            
            if cache_file.exists():
                try:
                    with open(cache_file, "rb") as f:
                        results[i] = pickle.load(f)
                except Exception as e:
                    logger.warning(f"Failed to load cached embedding: {e}")
                    texts_to_embed.append(text)
                    indices_to_embed.append(i)
            else:
                texts_to_embed.append(text)
                indices_to_embed.append(i)
    else:
        texts_to_embed = texts
        indices_to_embed = list(range(len(texts)))
    
    # Batch API call for uncached texts
    if texts_to_embed:
        logger.info(f"Fetching {len(texts_to_embed)} embeddings from OpenAI (cached: {len(texts) - len(texts_to_embed)})")
        try:
            response = openai.embeddings.create(
                model=EMBEDDING_MODEL,
                input=texts_to_embed
            )
            
            for i, embedding_obj in enumerate(response.data):
                original_idx = indices_to_embed[i]
                embedding = embedding_obj.embedding
                results[original_idx] = embedding
                
                # Save to cache
                if use_cache:
                    text = texts_to_embed[i]
                    cache_key = hashlib.md5(f"{EMBEDDING_MODEL}:{text}".encode()).hexdigest()
                    cache_file = CACHE_DIR / f"{cache_key}.pkl"
                    try:
                        with open(cache_file, "wb") as f:
                            pickle.dump(embedding, f)
                    except Exception as e:
                        logger.warning(f"Failed to cache embedding: {e}")
        except Exception as e:
            logger.error(f"Failed to get batch embeddings: {e}")
    
    return results


# Module-level singleton (created on import)
qdrant_client: Optional[QdrantClient] = create_qdrant_client()
COLLECTION_NAME = config.QDRANT_COLLECTION


def load_initial_data(kb_path: str = "salon_kb.md") -> None:
    """Loads the knowledge base into the QDrant collection using OpenAI embeddings with caching.

    This reads salon_kb.md, parses Q:/A: pairs, embeds them using OpenAI (with caching),
    and uploads to the collection.
    """
    if qdrant_client is None:
        logger.warning("Qdrant client not configured; skipping load_initial_data")
        return
    if not config.OPENAI_API_KEY:
        logger.warning("OpenAI API key not configured; skipping load_initial_data")
        return

    logger.info("Loading knowledge base into QDrant with OpenAI embeddings (cached)...")
    try:
        with open(kb_path, "r") as f:
            lines = f.readlines()

        # Parse all Q&A pairs first
        qa_pairs = []
        question = None
        
        for line in lines:
            if line.startswith("Q:"):
                question = line.strip("Q: ").strip()
            elif line.startswith("A:") and question is not None:
                answer = line.strip("A: ").strip()
                text_to_embed = f"Question: {question}\nAnswer: {answer}"
                qa_pairs.append({
                    "question": question,
                    "answer": answer,
                    "text": text_to_embed
                })
                question = None

        if not qa_pairs:
            logger.warning("No Q&A pairs found in %s. The knowledge base will be empty.", kb_path)
            return

        # Batch embed all texts (uses cache automatically)
        texts_to_embed = [pair["text"] for pair in qa_pairs]
        embeddings = get_openai_embeddings_batch(texts_to_embed, use_cache=True)
        
        # Create documents
        documents: List[models.Record] = []
        for i, (qa_pair, embedding) in enumerate(zip(qa_pairs, embeddings), start=1):
            if embedding is None:
                logger.warning(f"Failed to get embedding for: {qa_pair['question'][:50]}...")
                continue
            
            documents.append(
                models.Record(
                    id=i, 
                    vector=embedding, 
                    payload={
                        "question": qa_pair["question"], 
                        "answer": qa_pair["answer"], 
                        "text": qa_pair["text"]
                    }
                )
            )

        if not documents:
            logger.warning("Failed to create any document embeddings.")
            return

        # Recreate collection with OpenAI embedding dimensions
        qdrant_client.recreate_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=models.VectorParams(
                size=EMBEDDING_DIMENSIONS,
                distance=models.Distance.COSINE,
            ),
        )

        qdrant_client.upload_records(collection_name=COLLECTION_NAME, records=documents)
        logger.info(f"Successfully loaded {len(documents)} documents into QDrant with OpenAI embeddings.")

    except FileNotFoundError:
        logger.error("FATAL: %s not found. The knowledge base is empty.", kb_path)
    except Exception as e:
        logger.error(f"Error loading initial data: {e}")


def qdrant_search(query: str, limit: int = 1, score_threshold: float = 0.6):
    """Vectorize `query` using OpenAI and search Qdrant; returns list of results or []

    Each result is the raw object returned by qdrant_client.search.
    """
    if qdrant_client is None:
        logger.warning("Qdrant not available for search")
        return []
    
    # Get OpenAI embedding for the query
    qvec = get_openai_embedding(query)
    if qvec is None:
        logger.error("Failed to get embedding for search query")
        return []
    
    return qdrant_client.search(
        collection_name=COLLECTION_NAME, 
        query_vector=qvec, 
        limit=limit, 
        score_threshold=score_threshold
    )


def get_cache_stats() -> dict:
    """Get statistics about the embedding cache"""
    try:
        cache_files = list(CACHE_DIR.glob("*.pkl"))
        total_size = sum(f.stat().st_size for f in cache_files)
        return {
            "cache_dir": str(CACHE_DIR.absolute()),
            "cached_embeddings": len(cache_files),
            "total_size_bytes": total_size,
            "total_size_mb": round(total_size / (1024 * 1024), 2)
        }
    except Exception as e:
        logger.error(f"Failed to get cache stats: {e}")
        return {
            "cache_dir": str(CACHE_DIR.absolute()),
            "error": str(e)
        }


def clear_embedding_cache() -> int:
    """Clear all cached embeddings. Returns number of files deleted."""
    try:
        cache_files = list(CACHE_DIR.glob("*.pkl"))
        count = len(cache_files)
        for f in cache_files:
            f.unlink()
        logger.info(f"Cleared {count} cached embeddings")
        return count
    except Exception as e:
        logger.error(f"Failed to clear cache: {e}")
        return 0
