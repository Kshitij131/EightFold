"""
GitHub Loader — fetches user profile and top repos from the GitHub REST API.

Handles:
- GET /users/{username} for profile data.
- GET /users/{username}/repos?sort=stars&per_page=10 for repo languages.
- Retry with exponential backoff (up to 3 attempts).
- Respects Retry-After header for rate limits.
- Rejects organization profiles (type != "User").
- Returns failed SourceResult on 404 or exhausted retries.
- Optional GITHUB_TOKEN env var for authenticated requests.
"""

from __future__ import annotations

import os
import time
from typing import Any

import requests

from models.source_result import SourceResult
from pipeline.ingest.base_loader import BaseLoader


class GithubLoader(BaseLoader):
    """Load GitHub user profile and repo data."""

    API_BASE = "https://api.github.com"
    MAX_RETRIES = 3
    BACKOFF_BASE = 1.0  # seconds
    MAX_RATE_LIMIT_WAIT = 30  # seconds

    def __init__(self):
        super().__init__(source_name="github")
        token = os.environ.get("GITHUB_TOKEN", "")
        self._headers: dict[str, str] = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "EightFold-CandidatePipeline/1.0",
        }
        if token:
            self._headers["Authorization"] = f"Bearer {token}"

    def load(self, username: str = "", **kwargs) -> SourceResult:
        """Fetch GitHub profile and repos for a username."""
        if not username or not username.strip():
            return SourceResult.fail(
                source_name=self.source_name,
                error="No GitHub username provided.",
            )

        username = username.strip()
        warnings: list[str] = []

        # Fetch user profile
        profile = self._api_get(f"/users/{username}", warnings)
        if profile is None:
            return SourceResult.fail(
                source_name=self.source_name,
                error=f"Failed to fetch GitHub profile for '{username}' after retries.",
                warnings=warnings,
            )

        # Check for 404 (user not found) — returned as dict with "message"
        if isinstance(profile, dict) and profile.get("message") == "Not Found":
            return SourceResult.fail(
                source_name=self.source_name,
                error=f"GitHub user not found: {username}",
                warnings=warnings,
            )

        # Reject non-User profiles (orgs, bots)
        if profile.get("type") != "User":
            return SourceResult.fail(
                source_name=self.source_name,
                error=f"GitHub profile is type '{profile.get('type')}', not 'User'. Rejected.",
                warnings=warnings,
            )

        # Fetch repos
        repos = self._api_get(
            f"/users/{username}/repos?sort=stars&per_page=10",
            warnings,
        )
        if repos is None:
            repos = []
            warnings.append("Could not fetch repos; continuing with profile only.")

        return SourceResult.ok(
            source_name=self.source_name,
            data={
                "profile": profile,
                "repos": repos if isinstance(repos, list) else [],
            },
            warnings=warnings,
        )

    def _api_get(
        self,
        endpoint: str,
        warnings: list[str],
    ) -> Any:
        """Make a GET request with retry + rate-limit handling."""
        url = f"{self.API_BASE}{endpoint}"

        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                resp = requests.get(url, headers=self._headers, timeout=15)

                # Rate limit
                if resp.status_code == 403 and "rate limit" in resp.text.lower():
                    retry_after = resp.headers.get("Retry-After")
                    wait = min(
                        (
                            int(retry_after)
                            if retry_after
                            else self.BACKOFF_BASE * (2**attempt)
                        ),
                        self.MAX_RATE_LIMIT_WAIT,
                    )
                    warnings.append(
                        f"GitHub rate limited on attempt {attempt}; "
                        f"waiting {wait}s before retry."
                    )
                    time.sleep(wait)
                    continue

                # 404
                if resp.status_code == 404:
                    return {"message": "Not Found"}

                # Other errors
                if resp.status_code >= 400:
                    warnings.append(
                        f"GitHub API returned {resp.status_code} on attempt {attempt}."
                    )
                    if attempt < self.MAX_RETRIES:
                        time.sleep(self.BACKOFF_BASE * (2 ** (attempt - 1)))
                        continue
                    return None

                return resp.json()

            except requests.exceptions.Timeout:
                warnings.append(f"GitHub API timeout on attempt {attempt}.")
                if attempt < self.MAX_RETRIES:
                    time.sleep(self.BACKOFF_BASE * (2 ** (attempt - 1)))
                continue

            except requests.exceptions.RequestException as exc:
                warnings.append(f"GitHub API error on attempt {attempt}: {exc}")
                if attempt < self.MAX_RETRIES:
                    time.sleep(self.BACKOFF_BASE * (2 ** (attempt - 1)))
                continue

        return None
