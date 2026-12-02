"""Read-only GitHub REST client. It cannot push, merge, comment or change anything."""

from typing import Any

import httpx


class GitHubError(Exception):
    """Safe to show to users: never contains the token."""


class GitHubClient:
    def __init__(
        self,
        token: str,
        base_url: str,
        timeout: float = 15.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "ai-forge",
            },
        )

    def _get(self, path: str, **params: Any) -> Any:
        try:
            r = self._http.get(path, params=params or None)
        except httpx.HTTPError:
            raise GitHubError("GitHub could not be reached.") from None
        if r.status_code == 401:
            raise GitHubError("GitHub rejected the token. It may be wrong, expired or revoked.")
        if r.status_code == 403:
            raise GitHubError(
                "GitHub refused the request: the token lacks access or a rate limit was hit."
            )
        if r.status_code == 404:
            raise GitHubError("Not found on GitHub, or the token has no access to it.")
        if r.status_code >= 400:
            raise GitHubError(f"GitHub returned an error ({r.status_code}).")
        return r.json()

    def login(self) -> str:
        return str(self._get("/user")["login"])

    def repos(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self._get("/user/repos", per_page=min(limit, 100), sort="pushed")
        return [
            {
                "full_name": r["full_name"],
                "default_branch": r.get("default_branch", "main"),
                "private": bool(r.get("private")),
            }
            for r in rows
        ]

    def repo(self, full_name: str) -> dict[str, Any]:
        r = self._get(f"/repos/{full_name}")
        return {"full_name": r["full_name"], "default_branch": r.get("default_branch", "main")}
