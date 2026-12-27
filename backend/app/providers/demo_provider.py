from datetime import datetime
import json
from pathlib import Path

from app.providers.base import (
    CommenterExtractionResult,
    DataProvider,
    DiscoveryResult,
    ProviderCommenter,
    ProviderPost,
)


class DemoDatasetProvider(DataProvider):
    """Clearly labelled synthetic demonstration dataset provider.

    Uses reserved `demo://` references and `None` for real-world LinkedIn URLs.
    """

    def __init__(self, dataset_path: Path):
        self.dataset_path = dataset_path

    def _load(self) -> dict:
        if not self.dataset_path.exists():
            raise FileNotFoundError(f"Demo dataset not found at {self.dataset_path}")
        return json.loads(self.dataset_path.read_text(encoding="utf-8"))

    def discover_posts(self, phrase: str, limit: int = 5) -> DiscoveryResult:
        payload = self._load()
        raw_posts = payload.get("posts", [])
        phrase_lower = phrase.strip().lower()

        matched = [
            p for p in raw_posts
            if phrase_lower in (p.get("snippet") or "").lower()
            or phrase_lower in " ".join(p.get("tags", [])).lower()
        ]
        selected = (matched if matched else raw_posts)[:limit]

        posts = [
            ProviderPost(
                canonical_url=None,
                demo_reference=p["demo_reference"],
                author_name=p.get("author_name"),
                published_at=datetime.fromisoformat(p["published_at"]) if p.get("published_at") else None,
                snippet=p.get("snippet"),
            )
            for p in selected
        ]

        return DiscoveryResult(
            posts=posts,
            provider_name="demo_dataset_provider",
            source_mode="demo",
            provenance_status="SYNTHETIC",
            extraction_completeness="complete",
            limitations_disclosed={
                "is_synthetic": True,
                "disclosure": "Clearly labelled synthetic demonstration dataset; not live LinkedIn data.",
                "matched_phrase_count": len(matched),
            },
        )

    def extract_commenters(self, post: ProviderPost) -> CommenterExtractionResult:
        payload = self._load()
        raw_map = {p["demo_reference"]: p.get("commenters", []) for p in payload.get("posts", [])}
        raw_commenters = raw_map.get(post.demo_reference or "", [])

        commenters = [
            ProviderCommenter(
                provider_person_id=c.get("provider_person_id"),
                canonical_profile_url=None,
                demo_reference=c.get("demo_reference"),
                full_name=c["full_name"],
                current_role=c.get("current_role"),
                organisation=c.get("organisation"),
                location=c.get("location"),
                headline=c.get("headline"),
                experience_summary=c.get("experience_summary"),
                commented_at=datetime.fromisoformat(c["commented_at"]) if c.get("commented_at") else None,
                source_reference=c.get("demo_reference"),
            )
            for c in raw_commenters
        ]

        return CommenterExtractionResult(
            post_key=post.demo_reference or "",
            commenters=commenters,
            extraction_completeness="complete",
            limitations_disclosed={
                "is_synthetic": True,
                "disclosure": "Synthetic demonstration commenters; no real LinkedIn URLs.",
            },
        )

    def enrich_profile(self, person: ProviderCommenter) -> ProviderCommenter:
        # Synthetic records already carry their static fixture fields; return as-is.
        return person
