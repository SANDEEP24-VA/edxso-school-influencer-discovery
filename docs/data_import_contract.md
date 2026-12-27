# Data Import Contract (`POST /api/v1/imports`)

## 1. Supported Formats & Limits
- **Formats:** UTF-8 `.json` and `.csv` only.
- **Max File Size:** `5 MB` (`5,242,880` bytes).
- **Max Posts per Batch:** `5`.
- **Max Commenters per Batch:** `2,000`.
- **Mandatory Provenance Fields (Multipart Form):**
  - `original_source` (1–255 chars)
  - `authorization_basis` (1–255 chars)
  - `permitted_use` (1–255 chars)
  - `retrieval_date` (ISO-8601 datetime)

## 2. JSON Schema
```json
{
  "posts": [
    {
      "post_url": "https://www.linkedin.com/posts/example-post",
      "author_name": "Optional Author",
      "published_at": "2026-12-20T10:00:00Z",
      "snippet": "Optional post snippet",
      "commenters": [
        {
          "provider_person_id": "optional-id",
          "profile_url": "https://www.linkedin.com/in/example-profile",
          "full_name": "Required Name",
          "current_role": "Optional Role",
          "organisation": "Optional Org",
          "location": "Optional Location",
          "headline": "Optional Headline",
          "experience_summary": "Optional Experience"
        }
      ]
    }
  ]
}
```

## 3. CSV Columns
Required headers: `post_url`, `full_name`.  
Optional headers: `author_name`, `published_at`, `snippet`, `provider_person_id`, `profile_url`, `current_role`, `organisation`, `location`, `headline`, `experience_summary`, `commented_at`, `source_reference`.

## 4. Security & Validation Rules
- **URL Safety:** `https://` only; exact host allowlist (`linkedin.com`, `www.linkedin.com`); rejects IP literals, loopback/private/link-local addresses, misleading hostnames (e.g., `linkedin.com.evil.com`), embedded credentials, and non-443 ports.
- **Zero Server-Side Fetching:** Uploaded URLs are validated syntactically and canonicalized; the backend never makes HTTP requests to user-supplied URLs.
- **Duplicate Detection:** Rejects duplicate `post_url`s within a batch (`DUPLICATE_POST_IN_IMPORT`) and duplicate commenter IDs/URLs within the same post (`DUPLICATE_COMMENTER_IN_POST`).
- **Provenance Labelling:** All manual imports are stored with `provenance_status = "USER_ATTESTED"` and are never presented as independently verified.
