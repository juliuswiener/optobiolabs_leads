#!/usr/bin/env python3
"""
Service to search ROR organizations using pre-computed embeddings.
"""

import json
import numpy as np
from typing import List, Dict, Optional
from sklearn.metrics.pairwise import cosine_similarity
import os
import logging

# Optional dependency; degrade gracefully if not installed
try:  # pragma: no cover - import guard for environments without the package
    from sentence_transformers import SentenceTransformer  # type: ignore
except Exception:  # pragma: no cover - allow tests to import without dependency
    SentenceTransformer = None  # type: ignore

logger = logging.getLogger(__name__)


class RORSearcher:
    _instance = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super(RORSearcher, cls).__new__(cls)
        return cls._instance

    def __init__(self, embeddings_dir: str = "ror_embeddings"):
        """Initialize the ROR searcher with pre-computed embeddings."""
        if hasattr(self, "initialized") and self.initialized:
            return

        self.embeddings_dir = embeddings_dir
        self.model: Optional[object] = None
        self.embeddings = None
        self.metadata = None
        self.model_info = None

        self._load_data()
        self.initialized = True

    def _load_data(self):
        """Load embeddings, metadata, and model."""
        logger.info("Loading ROR embeddings...")

        try:
            # Load model info
            with open(os.path.join(self.embeddings_dir, "model_info.json"), "r") as f:
                self.model_info = json.load(f)

            # Load the same model used for creating embeddings (if available)
            if SentenceTransformer is None:
                logger.warning(
                    "sentence_transformers not installed; RORSearcher will be disabled."
                )
                self.model = None
            else:
                logger.info(f"Loading model: {self.model_info['model_name']}")
                self.model = SentenceTransformer(self.model_info["model_name"])

            # Load embeddings
            self.embeddings = np.load(
                os.path.join(self.embeddings_dir, "embeddings.npy")
            )

            # Load metadata
            with open(
                os.path.join(self.embeddings_dir, "metadata.json"),
                "r",
                encoding="utf-8",
            ) as f:
                self.metadata = json.load(f)

            logger.info(
                f"Loaded {len(self.embeddings)} embeddings for {self.model_info['num_organizations']} organizations"
            )
        except FileNotFoundError as e:
            logger.error(
                f"Could not load ROR embedding data from '{self.embeddings_dir}'. "
                f"Please run 'scripts/create_ror_embeddings.py' first. Details: {e}"
            )
            raise

    def search(
        self, query: str, top_k: int = 5, min_similarity: float = 0.8
    ) -> List[Dict]:
        """
        Search for organizations similar to the query.

        Args:
            query: Organization name to search for
            top_k: Number of top results to return
            min_similarity: Minimum cosine similarity threshold

        Returns:
            List of matching organizations with similarity scores
        """
        if not self.model:
            logger.error(
                "RORSearcher is not properly initialized. Cannot perform search."
            )
            return []

        # Encode the query
        query_embedding = self.model.encode([query])

        # Calculate similarities
        similarities = cosine_similarity(query_embedding, self.embeddings)[0]

        # Get top k indices
        # We get more than top_k here to account for filtering duplicates by ror_id
        top_indices = np.argsort(similarities)[::-1][: top_k * 2]

        # Prepare results
        results = []
        seen_ror_ids = set()

        for idx in top_indices:
            if len(results) >= top_k:
                break

            similarity = similarities[idx]

            if similarity < min_similarity:
                continue

            metadata = self.metadata[idx]
            ror_id = metadata["ror_id"]

            # Avoid duplicate ROR IDs in results
            if ror_id in seen_ror_ids:
                continue
            seen_ror_ids.add(ror_id)

            result = {
                "ror_id": ror_id,
                "ror_url": f"https://ror.org/{ror_id}",
                "primary_name": metadata["primary_name"],
                "matched_name": metadata["name_variant"],
                "similarity": float(similarity),
                "country": metadata["country"],
                "types": metadata["types"],
                "status": metadata["status"],
            }
            results.append(result)

        return results


# Global instance for easy access
try:
    ror_searcher_instance = RORSearcher()
except FileNotFoundError:
    ror_searcher_instance = None
    logger.warning(
        "Could not initialize RORSearcher instance. Embedding files not found."
    )
