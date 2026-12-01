from datetime import datetime, timezone

from fastapi.concurrency import run_in_threadpool
from supabase import Client, create_client

from app.settings import RuntimeSettings

RUNTIME_SETTINGS_COLUMNS = (
    "embedding_base_url",
    "embedding_model",
    "embedding_dimensions",
    "chat_base_url",
    "chat_model",
)
DOCUMENT_CHUNK_INSERT_BATCH_SIZE = 20


class SupabaseRepo:
    def __init__(self, settings: RuntimeSettings):
        if not settings.supabase_url or not settings.supabase_service_role_key:
            raise RuntimeError("Supabase URL and service role key are required.")
        self.settings = settings
        self.client: Client = create_client(settings.supabase_url, settings.supabase_service_role_key)

    async def get_runtime_settings(self) -> dict | None:
        response = (
            self.client.table("runtime_settings")
            .select(",".join(RUNTIME_SETTINGS_COLUMNS))
            .eq("id", "default")
            .maybe_single()
            .execute()
        )
        return response.data

    async def save_runtime_settings(self, settings: dict) -> None:
        payload = {
            "id": "default",
            **{column: settings[column] for column in RUNTIME_SETTINGS_COLUMNS},
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self.client.table("runtime_settings").upsert(payload, on_conflict="id").execute()

    async def match_chunks(
        self,
        embedding: list[float],
        query_text: str,
        match_count: int = 5,
        similarity_threshold: float = 0.2,
    ) -> list[dict]:
        params = {
            "query_embedding": embedding,
            "match_count": match_count,
            "similarity_threshold": similarity_threshold,
            "expected_embedding_model": self.settings.embedding_model,
            "expected_embedding_dimensions": self.settings.embedding_dimensions,
        }
        response = self.client.rpc(
            "match_document_chunks_hybrid_v2", {**params, "query_text": query_text}
        ).execute()
        return response.data or []

    async def save_answer_trace(self, question: str, response: dict, metadata: dict) -> None:
        self.client.table("answer_traces").insert({
            "id": metadata["trace_id"], "question": question,
            "response": response, "metadata": metadata,
            "chat_model": self.settings.chat_model,
            "embedding_model": self.settings.embedding_model,
        }).execute()

    async def save_feedback(self, trace_id: str, feedback: dict) -> None:
        self.client.table("answer_feedback").upsert(
            {"trace_id": trace_id, **feedback}, on_conflict="trace_id"
        ).execute()

    async def list_documents(self) -> list[dict]:
        response = self.client.table("documents").select("*").order("created_at", desc=True).execute()
        return response.data or []

    async def upload_original_file(self, storage_path: str, content: bytes, content_type: str) -> str:
        self.client.storage.from_(self.settings.supabase_storage_bucket).upload(
            path=storage_path,
            file=content,
            file_options={"content-type": content_type, "upsert": True},
        )
        return storage_path

    async def create_document(
        self,
        title: str,
        file_name: str,
        file_type: str,
        tags: list[str],
        storage_path: str | None = None,
    ) -> dict:
        document = self.client.table("documents").insert(
            {
                "title": title,
                "file_name": file_name,
                "file_type": file_type,
                "tags": tags,
                "status": "processing",
                "embedding_model": self.settings.embedding_model,
                "embedding_dimensions": self.settings.embedding_dimensions,
                "chunk_count": 0,
                "storage_path": storage_path,
            }
        ).execute()
        document_data = document.data[0]
        return {**document_data, "chunk_count": 0}

    async def save_document_chunks(
        self,
        document_id: str,
        chunks: list[str],
        embeddings: list[list[float]],
    ) -> None:
        await run_in_threadpool(self._save_document_chunks, document_id, chunks, embeddings)

    def _save_document_chunks(
        self, document_id: str, chunks: list[str], embeddings: list[list[float]]
    ) -> None:
        rows = [
            {
                "document_id": document_id,
                "content": chunk,
                "chunk_index": index,
                "token_estimate": max(1, len(chunk) // 4),
                "embedding": embedding,
            }
            for index, (chunk, embedding) in enumerate(zip(chunks, embeddings))
        ]
        for start in range(0, len(rows), DOCUMENT_CHUNK_INSERT_BATCH_SIZE):
            self.client.table("document_chunks").insert(
                rows[start : start + DOCUMENT_CHUNK_INSERT_BATCH_SIZE]
            ).execute()
        self.client.table("documents").update(
            {
                "status": "indexed",
                "chunk_count": len(chunks),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        ).eq("id", document_id).execute()

    async def update_document_status(self, document_id: str, status: str) -> None:
        await run_in_threadpool(
            self.client.table("documents").update(
                {"status": status, "updated_at": datetime.now(timezone.utc).isoformat()}
            ).eq("id", document_id).execute
        )

    async def delete_document(self, document_id: str) -> None:
        self.client.table("documents").delete().eq("id", document_id).execute()

    async def reset_demo(self) -> None:
        self.client.table("chat_sessions").delete().neq(
            "id", "00000000-0000-0000-0000-000000000000"
        ).execute()
        self.client.table("answer_traces").delete().neq(
            "id", "00000000-0000-0000-0000-000000000000"
        ).execute()
        self.client.table("documents").delete().neq(
            "id", "00000000-0000-0000-0000-000000000000"
        ).execute()

    async def save_chat(self, question: str, answer: str, citations: list[dict]) -> None:
        session = self.client.table("chat_sessions").insert({"title": question[:80]}).execute()
        session_id = session.data[0]["id"]
        self.client.table("chat_messages").insert(
            [
                {"session_id": session_id, "role": "user", "content": question, "citations": []},
                {
                    "session_id": session_id,
                    "role": "assistant",
                    "content": answer,
                    "citations": citations,
                },
            ]
        ).execute()
