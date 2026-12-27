from dataclasses import dataclass
import threading
from typing import Protocol

import numpy as np

from app.config import settings
from app.ml.taxonomy import PERSONA_CATEGORIES, TAXONOMY_VERSION

FIELD_WEIGHTS: dict[str, float] = {
    "current_role": 0.30,
    "headline": 0.25,
    "organisation": 0.20,
    "experience_summary": 0.15,
    "school_evidence": 0.10,
}

MAX_FIELD_CHARS = 1200  # Bounds oversized fields cleanly while preserving role/headline/org


class EmbeddingModelUnavailableError(RuntimeError):
    """Raised when the configured embedding model cannot be loaded."""


class EmbeddingBackend(Protocol):
    model_id: str
    model_version: str
    vector_dim: int

    def encode(self, texts: list[str]) -> np.ndarray:
        ...


_MODEL_CACHE: dict[str, object] = {}
_MODEL_LOCK = threading.Lock()


class SentenceTransformerBackend:
    """Lazy-loaded, process-cached SentenceTransformers backend for all-MiniLM-L6-v2."""

    def __init__(self, model_id: str = settings.embedding_model_id):
        self.model_id = model_id
        self.model_version = "1.0"
        self.vector_dim = 384
        self._model = None

    def _load(self):
        if self._model is not None:
            return
        with _MODEL_LOCK:
            cached = _MODEL_CACHE.get(self.model_id)
            if cached is not None:
                self._model = cached
                return
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise EmbeddingModelUnavailableError(
                    "sentence-transformers package is not installed; cannot compute semantic embeddings."
                ) from exc
            try:
                loaded = SentenceTransformer(self.model_id)
                _MODEL_CACHE[self.model_id] = loaded
                self._model = loaded
            except Exception as exc:
                raise EmbeddingModelUnavailableError(
                    f"Failed to load embedding model '{self.model_id}': {exc}"
                ) from exc

    def encode(self, texts: list[str]) -> np.ndarray:
        self._load()
        vecs = self._model.encode(texts, normalize_embeddings=True)  # type: ignore[union-attr]
        return np.asarray(vecs, dtype=np.float32)


@dataclass(slots=True)
class SemanticProfileResult:
    status: str  # "ASSESSED" | "INSUFFICIENT_EVIDENCE"
    persona_similarities: dict[str, float]
    semantic_agg_score: float | None
    semantic_rating: int | None
    present_fields: list[str]
    renormalized_weights: dict[str, float]
    embedding_model_id: str
    preprocessing_version: str
    persona_reference_version: str
    vector_dim: int


def normalize_field_text(text: str | None) -> str | None:
    if not text:
        return None
    cleaned = " ".join(text.split()).strip()
    if not cleaned:
        return None
    return cleaned[:MAX_FIELD_CHARS]


def l2_normalize(vec: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vec))
    if norm == 0.0:
        return vec
    return vec / norm


def map_semantic_score_to_rating(s_agg: float, thresholds: list[float]) -> int:
    """Map S_agg in [0, 1] to 0..5 using fixed/persisted thresholds [t1, t2, t3, t4, t5]."""
    for idx, t in enumerate(thresholds):
        if s_agg < t:
            return idx
    return 5


class FieldAwareSemanticEmbedder:
    """Computes L2-normalized field-aware profile vectors and persona similarities."""

    def __init__(
        self,
        backend: EmbeddingBackend | None = None,
        thresholds: list[float] | None = None,
    ):
        self.backend = backend or SentenceTransformerBackend()
        self.thresholds = thresholds or list(settings.semantic_thresholds)
        self._persona_vectors: dict[str, np.ndarray] | None = None

    def _ensure_persona_vectors(self) -> dict[str, np.ndarray]:
        if self._persona_vectors is None:
            texts = [p.reference_text for p in PERSONA_CATEGORIES]
            vecs = self.backend.encode(texts)
            self._persona_vectors = {
                p.persona_id: l2_normalize(np.asarray(vecs[i], dtype=np.float32))
                for i, p in enumerate(PERSONA_CATEGORIES)
            }
        return self._persona_vectors

    def evaluate_profile(
        self,
        fields: dict[str, str | None],
        *,
        min_meaningful_fields: int = 2,
        min_total_tokens: int = 5,
    ) -> SemanticProfileResult:
        present: dict[str, str] = {}
        for key in FIELD_WEIGHTS:
            norm = normalize_field_text(fields.get(key))
            if norm:
                present[key] = norm

        total_tokens = sum(len(v.split()) for v in present.values())
        if len(present) < min_meaningful_fields or total_tokens < min_total_tokens:
            return SemanticProfileResult(
                status="INSUFFICIENT_EVIDENCE",
                persona_similarities={},
                semantic_agg_score=None,
                semantic_rating=None,
                present_fields=list(present.keys()),
                renormalized_weights={},
                embedding_model_id=self.backend.model_id,
                preprocessing_version=settings.preprocessing_version,
                persona_reference_version=TAXONOMY_VERSION,
                vector_dim=self.backend.vector_dim,
            )

        raw_weight_sum = sum(FIELD_WEIGHTS[k] for k in present)
        renorm_weights = {k: round(FIELD_WEIGHTS[k] / raw_weight_sum, 6) for k in present}

        ordered_keys = list(present.keys())
        field_vecs = self.backend.encode([present[k] for k in ordered_keys])

        pooled = np.zeros(field_vecs.shape[1], dtype=np.float32)
        for idx, key in enumerate(ordered_keys):
            pooled += renorm_weights[key] * l2_normalize(np.asarray(field_vecs[idx], dtype=np.float32))
        profile_vec = l2_normalize(pooled)

        persona_vecs = self._ensure_persona_vectors()
        sims: dict[str, float] = {}
        for pid, pvec in persona_vecs.items():
            cos = float(np.dot(profile_vec, pvec))
            sims[pid] = round(max(0.0, cos), 6)  # Clamp negative cosine to 0.0

        sorted_sims = sorted(sims.values(), reverse=True)
        top_1 = sorted_sims[0]
        top_2_mean = sum(sorted_sims[:2]) / min(2, len(sorted_sims))
        s_agg = round(0.70 * top_1 + 0.30 * top_2_mean, 6)
        rating = map_semantic_score_to_rating(s_agg, self.thresholds)

        return SemanticProfileResult(
            status="ASSESSED",
            persona_similarities=sims,
            semantic_agg_score=s_agg,
            semantic_rating=rating,
            present_fields=ordered_keys,
            renormalized_weights=renorm_weights,
            embedding_model_id=self.backend.model_id,
            preprocessing_version=settings.preprocessing_version,
            persona_reference_version=TAXONOMY_VERSION,
            vector_dim=int(profile_vec.shape[0]),
        )
