from app.providers.base import (
    CommenterExtractionResult,
    DataProvider,
    DiscoveryResult,
    ProviderCommenter,
    ProviderPost,
)


class AuthorisedProviderNotConfiguredError(RuntimeError):
    """Raised when Authorised Provider Mode is invoked without licensed credentials."""


class AuthorisedProvider(DataProvider):
    """Pluggable adapter stub for future official partner or licensed third-party APIs."""

    def __init__(self, enabled: bool = False, provider_name: str = ""):
        self.enabled = enabled
        self.provider_name = provider_name

    def discover_posts(self, phrase: str, limit: int = 5) -> DiscoveryResult:
        if not self.enabled:
            raise AuthorisedProviderNotConfiguredError(
                "No authorised live LinkedIn discovery provider is configured. "
                "Use manual_import or demo mode."
            )
        raise NotImplementedError("Connect licensed provider SDK here when credentials are provisioned.")

    def extract_commenters(self, post: ProviderPost) -> CommenterExtractionResult:
        if not self.enabled:
            raise AuthorisedProviderNotConfiguredError(
                "No authorised live LinkedIn commenter provider is configured."
            )
        raise NotImplementedError("Connect licensed provider SDK here when credentials are provisioned.")

    def enrich_profile(self, person: ProviderCommenter) -> ProviderCommenter:
        if not self.enabled:
            raise AuthorisedProviderNotConfiguredError(
                "No authorised live LinkedIn enrichment provider is configured."
            )
        raise NotImplementedError("Connect licensed provider SDK here when credentials are provisioned.")
