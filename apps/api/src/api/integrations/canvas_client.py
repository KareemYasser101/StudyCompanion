import asyncio
import logging
import re
from typing import Any

import httpx

logger = logging.getLogger(__name__)

CANVAS_TIMEOUT_SECONDS = 10.0
CANVAS_MAX_CONCURRENCY = 5
CANVAS_PER_PAGE = 100
MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024

_LINK_NEXT_RE = re.compile(r'<([^>]+)>\s*;\s*rel="next"')


class CanvasError(Exception):
    """Base Canvas API integration error."""


class CanvasAuthError(CanvasError):
    """Raised when the Canvas token is invalid, expired, or revoked (HTTP 401)."""


class CanvasRateLimited(CanvasError):
    """Raised when Canvas throttles the client (HTTP 429 or rate-limit 403)."""


def parse_next_link(link_header: str | None) -> str | None:
    """Extract the `rel=\"next\"` URL from a Canvas Link response header."""
    if not link_header:
        return None
    match = _LINK_NEXT_RE.search(link_header)
    if match:
        return match.group(1)
    return None


class CanvasClient:
    """Async Canvas LMS REST API client with Link pagination and bounded concurrency."""

    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        timeout: float = CANVAS_TIMEOUT_SECONDS,
        max_concurrency: int = CANVAS_MAX_CONCURRENCY,
    ) -> None:
        cleaned = base_url.strip().rstrip("/")
        if not cleaned:
            raise CanvasError("CANVAS_BASE_URL is not configured.")
        self._base_url = cleaned
        self._token = token
        self._timeout = timeout
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(self._timeout),
            follow_redirects=True,
            headers={
                "Authorization": f"Bearer {self._token}",
                "Accept": "application/json",
            },
        )

    async def __aenter__(self) -> "CanvasClient":
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    def _check_response(self, response: httpx.Response, *, context: str) -> None:
        status = response.status_code
        if status == 401:
            raise CanvasAuthError("Canvas token is invalid or expired.")
        if status == 429:
            raise CanvasRateLimited(f"Canvas rate limit hit while fetching {context}.")
        if status == 403:
            body_lower = response.text.lower()
            if "rate limit" in body_lower or "throttl" in body_lower:
                raise CanvasRateLimited(f"Canvas rate limit hit while fetching {context}.")
            # Some Canvas endpoints return 403 when a course disables a tab (e.g. Files or Quizzes)
            raise CanvasError(f"Canvas denied access to {context} (HTTP 403).")
        if status >= 400:
            raise CanvasError(f"Canvas request for {context} failed with HTTP {status}.")

    async def _get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        context: str,
    ) -> tuple[Any, httpx.Headers]:
        async with self._semaphore:
            try:
                response = await self._client.get(url, params=params)
            except httpx.TimeoutException as exc:
                raise CanvasError(f"Canvas request timed out while fetching {context}.") from exc
            except httpx.HTTPError as exc:
                raise CanvasError(f"Network error contacting Canvas while fetching {context}.") from exc

        self._check_response(response, context=context)
        try:
            data = response.json()
        except ValueError as exc:
            raise CanvasError(f"Canvas returned invalid JSON for {context}.") from exc
        return data, response.headers

    async def _get_paginated(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        context: str,
    ) -> list[dict[str, Any]]:
        query = dict(params or {})
        query.setdefault("per_page", CANVAS_PER_PAGE)

        items: list[dict[str, Any]] = []
        next_url: str | None = path
        next_params: dict[str, Any] | None = query
        pages_fetched = 0

        while next_url is not None and pages_fetched < 100:
            data, headers = await self._get_json(next_url, params=next_params, context=context)
            if isinstance(data, list):
                items.extend(entry for entry in data if isinstance(entry, dict))
            next_url = parse_next_link(headers.get("Link") or headers.get("link"))
            next_params = None  # Link URLs already include query parameters
            pages_fetched += 1

        return items

    async def get_self(self) -> dict[str, Any]:
        data, _ = await self._get_json("/api/v1/users/self", context="user profile")
        if not isinstance(data, dict):
            raise CanvasError("Unexpected Canvas user profile response.")
        return data

    async def list_active_courses(self) -> list[dict[str, Any]]:
        return await self._get_paginated(
            "/api/v1/courses",
            params={"enrollment_state": "active"},
            context="active courses",
        )

    async def list_course_files(self, canvas_course_id: str) -> list[dict[str, Any]]:
        return await self._get_paginated(
            f"/api/v1/courses/{canvas_course_id}/files",
            context=f"course {canvas_course_id} files",
        )

    async def list_course_assignments(self, canvas_course_id: str) -> list[dict[str, Any]]:
        return await self._get_paginated(
            f"/api/v1/courses/{canvas_course_id}/assignments",
            context=f"course {canvas_course_id} assignments",
        )

    async def list_course_quizzes(self, canvas_course_id: str) -> list[dict[str, Any]]:
        return await self._get_paginated(
            f"/api/v1/courses/{canvas_course_id}/quizzes",
            context=f"course {canvas_course_id} quizzes",
        )

    async def download_file(
        self,
        url: str,
        *,
        max_bytes: int = MAX_DOWNLOAD_BYTES,
    ) -> bytes | None:
        """Download a Canvas file up to `max_bytes`; returns None if file exceeds limit."""
        async with self._semaphore:
            try:
                # Canvas file download URLs may point to S3/CDN; only send auth to the Canvas host
                headers = {}
                if url.startswith(self._base_url) or url.startswith("/"):
                    headers["Authorization"] = f"Bearer {self._token}"
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(max(self._timeout, 30.0)),
                    follow_redirects=True,
                ) as dl_client:
                    async with dl_client.stream("GET", url, headers=headers) as response:
                        if response.status_code == 401:
                            raise CanvasAuthError("Canvas token is invalid or expired.")
                        if response.status_code == 429:
                            raise CanvasRateLimited("Canvas rate limit hit while downloading file.")
                        if response.status_code >= 400:
                            raise CanvasError(
                                f"Canvas file download failed with HTTP {response.status_code}."
                            )
                        chunks: list[bytes] = []
                        total = 0
                        async for piece in response.aiter_bytes(chunk_size=1024 * 256):
                            total += len(piece)
                            if total > max_bytes:
                                return None
                            chunks.append(piece)
                        return b"".join(chunks)
            except (CanvasAuthError, CanvasRateLimited, CanvasError):
                raise
            except httpx.TimeoutException as exc:
                raise CanvasError("Canvas file download timed out.") from exc
            except httpx.HTTPError as exc:
                raise CanvasError("Network error while downloading file from Canvas.") from exc
