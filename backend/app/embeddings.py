import asyncio

import httpx

from app.settings import RuntimeSettings

EMBEDDING_BATCH_SIZE = 10
EMBEDDING_MAX_CONCURRENCY = 4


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
                        response = await client.post(
                            f"{self.settings.embedding_base_url.rstrip('/')}/embeddings",
                            headers={"Authorization": f"Bearer {self.settings.embedding_api_key}"},
                            json={
                                "model": self.settings.embedding_model,
                                "input": batch,
                                "dimensions": self.settings.embedding_dimensions,
                            },
                        )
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
                reason = "embedding_rate_limit_or_quota"
            elif status_code == 400:
                detail = ""
                try:
                    error = exc.response.json().get("error", {})
                    detail = str(error.get("message") or error.get("code") or "")
                except Exception:
                    detail = exc.response.text[:300]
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
