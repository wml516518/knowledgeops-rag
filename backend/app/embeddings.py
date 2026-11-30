import asyncio

import httpx

from app.settings import RuntimeSettings

EMBEDDING_BATCH_SIZE = 10
EMBEDDING_MAX_CONCURRENCY = 2
EMBEDDING_MAX_ATTEMPTS = 5
EMBEDDING_RETRY_BASE_DELAY_SECONDS = 1.0
EMBEDDING_RETRY_MAX_DELAY_SECONDS = 8.0
EMBEDDING_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def _provider_error_text(response: httpx.Response) -> str:
    try:
        error = response.json().get("error", {})
        return str(error.get("code") or error.get("type") or error.get("message") or "")
    except Exception:
        return response.text[:300]


def _is_quota_exhaustion(response: httpx.Response) -> bool:
    if response.status_code != 429:
        return False
    detail = _provider_error_text(response).lower()
    quota_markers = (
        "allocationquota",
        "insufficient_quota",
        "freetieronly",
        "budgetlimitexceeded",
        "prepaidbilloverdue",
        "postpaidbilloverdue",
        "commoditynotpurchased",
        "arrearage",
    )
    return any(marker in detail for marker in quota_markers)


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    retry_after = response.headers.get("Retry-After")
    if retry_after:
        try:
            return min(float(retry_after), EMBEDDING_RETRY_MAX_DELAY_SECONDS)
        except ValueError:
            pass
    return min(
        EMBEDDING_RETRY_BASE_DELAY_SECONDS * (2**attempt),
        EMBEDDING_RETRY_MAX_DELAY_SECONDS,
    )


class EmbeddingConfigError(Exception):
    """A safe, user-facing reason why the configured embedding service failed."""

    def __init__(self, reason: str, status_code: int | None = None):
        self.reason = reason
        self.status_code = status_code
        super().__init__(reason)


class EmbeddingClient:
    def __init__(self, settings: RuntimeSettings):
        self.settings = settings

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not self.settings.embedding_api_key:
            raise EmbeddingConfigError("missing_embedding_api_key")

        try:
            async with httpx.AsyncClient(timeout=60) as client:
                semaphore = asyncio.Semaphore(EMBEDDING_MAX_CONCURRENCY)

                async def embed_batch(batch: list[str]) -> list[list[float]]:
                    async with semaphore:
                        response = None
                        for attempt in range(EMBEDDING_MAX_ATTEMPTS):
                            response = await client.post(
                                f"{self.settings.embedding_base_url.rstrip('/')}/embeddings",
                                headers={"Authorization": f"Bearer {self.settings.embedding_api_key}"},
                                json={
                                    "model": self.settings.embedding_model,
                                    "input": batch,
                                    "dimensions": self.settings.embedding_dimensions,
                                },
                            )
                            should_retry = response.status_code in EMBEDDING_RETRYABLE_STATUS_CODES
                            if response.status_code == 429 and _is_quota_exhaustion(response):
                                should_retry = False
                            if not should_retry or attempt + 1 >= EMBEDDING_MAX_ATTEMPTS:
                                break
                            await asyncio.sleep(_retry_delay(response, attempt))
                        assert response is not None
                        response.raise_for_status()
                        payload = response.json()
                        batch_embeddings = [item["embedding"] for item in payload["data"]]
                        if len(batch_embeddings) != len(batch):
                            raise ValueError("Embedding provider returned an incomplete batch.")
                        return batch_embeddings

                batches = [
                    texts[start : start + EMBEDDING_BATCH_SIZE]
                    for start in range(0, len(texts), EMBEDDING_BATCH_SIZE)
                ]
                embedded_batches = await asyncio.gather(
                    *(embed_batch(batch) for batch in batches)
                )
                embeddings: list[list[float]] = []
                for batch_embeddings in embedded_batches:
                    embeddings.extend(batch_embeddings)
                return embeddings
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            if status_code in (401, 403):
                reason = "embedding_api_key_rejected"
            elif status_code == 404:
                reason = "embedding_endpoint_or_model_not_found"
            elif status_code == 429:
                reason = (
                    "embedding_quota_exhausted"
                    if _is_quota_exhaustion(exc.response)
                    else "embedding_rate_limit_or_quota"
                )
            elif status_code == 400:
                detail = _provider_error_text(exc.response)
                lowered = detail.lower()
                if "dimension" in lowered or "dimensions" in lowered:
                    reason = "embedding_dimensions_not_supported"
                elif "model" in lowered:
                    reason = "embedding_model_not_found"
                else:
                    reason = "embedding_invalid_request"
            else:
                reason = f"embedding_provider_error_{status_code}"
            raise EmbeddingConfigError(reason, status_code) from exc
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise EmbeddingConfigError("embedding_connection_failed") from exc
        except (KeyError, TypeError, ValueError) as exc:
            raise EmbeddingConfigError("embedding_invalid_response") from exc
