from datetime import datetime

from app.models.entities import ImportBatch
from app.providers.base import (
    CommenterExtractionResult,
    DataProvider,
    DiscoveryResult,
    ProviderCommenter,
    ProviderPost,
)
from app.services.url_validator import validate_and_canonicalize_linkedin_url


class ManualImportProvider(DataProvider):
    """Reads validated USER_ATTESTED import batches without external network requests."""

    def __init__(self, import_batch: ImportBatch):
        self.import_batch = import_batch

    def discover_posts(self, phrase: str, limit: int = 5) -> DiscoveryResult:
        raw_posts = self.import_batch.raw_payload.get("posts", [])
        phrase_lower = phrase.strip().lower()
        phrase_matched = [
            p for p in raw_posts
            if phrase_lower in (p.get("snippet") or "").lower()
        ]

        posts = [
            ProviderPost(
                canonical_url=validate_and_canonicalize_linkedin_url(p["post_url"], expected_kind="post"),
                demo_reference=None,
                author_name=p.get("author_name"),
                published_at=datetime.fromisoformat(p["published_at"]) if p.get("published_at") else None,
                snippet=p.get("snippet"),
            )
            for p in raw_posts[:limit]
        ]

        return DiscoveryResult(
            posts=posts,
            provider_name="manual_import_provider",
            source_mode="manual_import",
            provenance_status="USER_ATTESTED",
            extraction_completeness="partial",
            limitations_disclosed={
                "is_synthetic": False,
                "disclosure": "User-supplied authorised import; not live LinkedIn phrase discovery.",
                "original_source": self.import_batch.original_source,
                "authorization_basis": self.import_batch.authorization_basis,
                "phrase_matched_in_snippet_count": len(phrase_matched),
            },
        )

    def extract_commenters(self, post: ProviderPost) -> CommenterExtractionResult:
        raw_posts = self.import_batch.raw_payload.get("posts", [])
        raw_by_url = {
            validate_and_canonicalize_linkedin_url(p["post_url"], expected_kind="post"): p.get("commenters", [])
            for p in raw_posts
        }
        raw_commenters = raw_by_url.get(post.canonical_url or "", [])

        commenters = [
            ProviderCommenter(
                provider_person_id=c.get("provider_person_id"),
                canonical_profile_url=(
                    validate_and_canonicalize_linkedin_url(c["profile_url"], expected_kind="profile")
                    if c.get("profile_url")
                    else None
                ),
                demo_reference=None,
                full_name=c["full_name"],
                current_role=c.get("current_role"),
                organisation=c.get("organisation"),
                location=c.get("location"),
                headline=c.get("headline"),
                experience_summary=c.get("experience_summary"),
                commented_at=datetime.fromisoformat(c["commented_at"]) if c.get("commented_at") else None,
                source_reference=c.get("source_reference"),
            )
            for c in raw_commenters
        ]

        return CommenterExtractionResult(
            post_key=post.canonical_url or "",
            commenters=commenters,
            extraction_completeness="partial",
            limitations_disclosed={
                "disclosure": "Commenter list reflects only records supplied in the validated import batch."
            },
        )

    def enrich_profile(self, person: ProviderCommenter) -> ProviderCommenter:
        # ManualImportProvider never fetches external URLs; returns supplied fields only.
        return person
