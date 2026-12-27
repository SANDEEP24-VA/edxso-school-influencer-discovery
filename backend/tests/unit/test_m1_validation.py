import json
from pathlib import Path
import pytest

from app.providers.authorised_provider import AuthorisedProvider, AuthorisedProviderNotConfiguredError
from app.providers.demo_provider import DemoDatasetProvider
from app.services.url_validator import UnsafeURLError, validate_and_canonicalize_linkedin_url


def test_url_validator_canonicalizes_valid_linkedin_urls():
    post_url = validate_and_canonicalize_linkedin_url(
        "https://linkedin.com/posts/demo-k12-edtech-01/?utm_source=share#frag",
        expected_kind="post",
    )
    assert post_url == "https://www.linkedin.com/posts/demo-k12-edtech-01"

    profile_url = validate_and_canonicalize_linkedin_url(
        "https://www.linkedin.com/in/demo-radhika-nair/",
        expected_kind="profile",
    )
    assert profile_url == "https://www.linkedin.com/in/demo-radhika-nair"


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://www.linkedin.com/in/test",
        "https://127.0.0.1/in/test",
        "https://10.0.0.5/in/test",
        "https://169.254.169.254/latest/meta-data",
        "https://evil.com/in/test",
        "https://linkedin.com.evil.com/in/test",
        "https://evillinkedin.com/in/test",
        "https://user:pass@www.linkedin.com/in/test",
        "https://www.linkedin.com:8443/in/test",
        "https://www.linkedin.com/in/test with space",
    ],
)
def test_url_validator_rejects_ssrf_and_misleading_hosts(bad_url: str):
    with pytest.raises(UnsafeURLError):
        validate_and_canonicalize_linkedin_url(bad_url)


def test_demo_dataset_has_five_synthetic_posts_and_no_linkedin_urls():
    demo_path = Path(__file__).resolve().parents[3] / "data" / "demo" / "k12_b2b_sales.json"
    raw_text = demo_path.read_text(encoding="utf-8")
    assert "linkedin.com" not in raw_text.lower()

    raw_json = json.loads(raw_text)
    assert raw_json["provenance_status"] == "SYNTHETIC"
    assert len(raw_json["posts"]) == 5

    provider = DemoDatasetProvider(demo_path)
    discovery = provider.discover_posts("K12 B2B Sales", limit=5)
    assert len(discovery.posts) == 5
    assert discovery.provenance_status == "SYNTHETIC"
    assert discovery.limitations_disclosed["is_synthetic"] is True

    person_ids = []
    names = []
    for post in discovery.posts:
        assert post.canonical_url is None
        assert post.demo_reference.startswith("demo://post/")
        ext = provider.extract_commenters(post)
        for c in ext.commenters:
            assert c.canonical_profile_url is None
            if c.provider_person_id:
                person_ids.append(c.provider_person_id)
            names.append(c.full_name)

    # Repeated commenters across posts
    assert len(person_ids) > len(set(person_ids))
    # Ambiguous identity case (same name without provider_person_id)
    assert names.count("Kiran Rao (Synthetic)") == 2


def test_authorised_provider_fails_closed_when_unconfigured():
    provider = AuthorisedProvider(enabled=False)
    with pytest.raises(AuthorisedProviderNotConfiguredError):
        provider.discover_posts("K12 B2B Sales")
