from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


@dataclass(slots=True)
class ProviderPost:
    canonical_url: str | None
    demo_reference: str | None
    author_name: str | None
    published_at: datetime | None
    snippet: str | None


@dataclass(slots=True)
class ProviderCommenter:
    provider_person_id: str | None
    canonical_profile_url: str | None
    demo_reference: str | None
    full_name: str
    current_role: str | None = None
    organisation: str | None = None
    location: str | None = None
    headline: str | None = None
    experience_summary: str | None = None
    commented_at: datetime | None = None
    source_reference: str | None = None


@dataclass(slots=True)
class DiscoveryResult:
    posts: list[ProviderPost]
    provider_name: str
    source_mode: str
    provenance_status: str
    extraction_completeness: str
    limitations_disclosed: dict = field(default_factory=dict)


@dataclass(slots=True)
class CommenterExtractionResult:
    post_key: str
    commenters: list[ProviderCommenter]
    extraction_completeness: str
    limitations_disclosed: dict = field(default_factory=dict)


class DataProvider(ABC):
    """Provider-independent acquisition contract (Architecture v2.2)."""

    @abstractmethod
    def discover_posts(self, phrase: str, limit: int = 5) -> DiscoveryResult:
        """Return up to `limit` qualifying recent posts for `phrase`."""

    @abstractmethod
    def extract_commenters(self, post: ProviderPost) -> CommenterExtractionResult:
        """Extract all accessible commenters for a single discovered post."""

    @abstractmethod
    def enrich_profile(self, person: ProviderCommenter) -> ProviderCommenter:
        """Enrich available professional fields for a commenter without fabricating data."""
