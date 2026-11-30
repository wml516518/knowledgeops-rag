import logging
import secrets
import uuid

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.chat_client import ChatClient
from app.chunking import MAX_DOCUMENT_CHUNKS, chunk_text
from app.embeddings import EmbeddingClient, EmbeddingConfigError
from app.files import extract_text, validate_upload_name
from app.rag import RagService
from app.schemas import (
    AskRequest,
    AskResponse,
    DocumentSummary,
    HealthResponse,
    UpdateRuntimeSettings,
    FeedbackRequest,
)
from app.settings import RuntimeSettings, get_settings
from app.supabase_repo import SupabaseRepo


logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(title="KnowledgeOps RAG API")
    settings = get_settings()
    stored_runtime_values: dict | None = None
    stored_runtime_loaded = False

    async def get_runtime() -> RuntimeSettings:
        nonlocal stored_runtime_values, stored_runtime_loaded
        base_runtime = settings.runtime
        if not stored_runtime_loaded:
            try:
                repo = SupabaseRepo(base_runtime)
                persisted = await repo.get_runtime_settings()
                if persisted:
                    public_settings = UpdateRuntimeSettings.model_validate(
                        {
                            **UpdateRuntimeSettings.model_validate(base_runtime.model_dump()).model_dump(),
                            **persisted,
                        }
                    )
                    stored_runtime_values = public_settings.model_dump()
                stored_runtime_loaded = True
            except Exception:
                # The API remains usable with environment defaults until Supabase
                # is reachable and the runtime_settings table has been installed.
                pass
        return base_runtime.model_copy(update=stored_runtime_values or {})

    @app.get("/api/health", response_model=HealthResponse)
    async def health(runtime: RuntimeSettings = Depends(get_runtime)) -> HealthResponse:
        return HealthResponse(
            status="ok",
            chat_model=runtime.chat_model,
            embedding_model=runtime.embedding_model,
            embedding_dimensions=runtime.embedding_dimensions,
        )

    @app.get("/api/settings", response_model=UpdateRuntimeSettings)
    async def read_runtime_settings(
        runtime: RuntimeSettings = Depends(get_runtime),
    ) -> UpdateRuntimeSettings:
        return UpdateRuntimeSettings.model_validate(runtime.model_dump())

    def check_settings_password(password: str | None) -> None:
        if not settings.settings_admin_password:
            raise HTTPException(
                status_code=503,
                detail="Settings updates are disabled because SETTINGS_ADMIN_PASSWORD is not configured.",
            )
        if not password or not secrets.compare_digest(password, settings.settings_admin_password):
            raise HTTPException(status_code=401, detail="Invalid settings password.")

    @app.put("/api/settings", response_model=UpdateRuntimeSettings)
    async def update_runtime_settings(
        payload: UpdateRuntimeSettings,
        admin_password: str | None = Header(default=None, alias="X-Settings-Password"),
        runtime: RuntimeSettings = Depends(get_runtime),
    ) -> UpdateRuntimeSettings:
        nonlocal stored_runtime_values, stored_runtime_loaded
        check_settings_password(admin_password)
        candidate = RuntimeSettings.model_validate(
            {
                **runtime.model_dump(),
                **payload.model_dump(),
            }
        )

        try:
            await EmbeddingClient(candidate).embed_texts(["connectivity check"])
        except EmbeddingConfigError as exc:
            raise HTTPException(status_code=503, detail=exc.reason) from exc
        except Exception as exc:
            raise HTTPException(status_code=503, detail="embedding_service_unavailable") from exc

        try:
            repo = SupabaseRepo(runtime)
            await repo.save_runtime_settings(payload.model_dump())
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail="Unable to persist settings. Check Supabase access and apply the latest schema.",
            ) from exc

        stored_runtime_values = payload.model_dump()
        stored_runtime_loaded = True
        return payload

    @app.get("/api/documents", response_model=list[DocumentSummary])
    async def list_documents(runtime: RuntimeSettings = Depends(get_runtime)) -> list[DocumentSummary]:
        try:
            repo = SupabaseRepo(runtime)
            return [DocumentSummary(**item) for item in await repo.list_documents()]
        except Exception:
            logger.exception("document_library_request_failed")
            raise HTTPException(status_code=503, detail="document_library_unavailable")

    @app.post("/api/documents", response_model=DocumentSummary)
    async def upload_document(
        file: UploadFile = File(...),
        tags: str = Form(default=""),
        save_original: bool = Form(default=False),
        runtime: RuntimeSettings = Depends(get_runtime),
    ) -> DocumentSummary:
        content = await file.read()
        if len(content) > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File size must be 5 MB or less.")

        try:
            file_type = validate_upload_name(file.filename or "")
            text = extract_text(file.filename or "", content)
            chunks = chunk_text(text)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if not chunks:
            raise HTTPException(status_code=400, detail="No readable text was found in this file.")
        if len(chunks) > MAX_DOCUMENT_CHUNKS:
            raise HTTPException(status_code=400, detail="File contains more text than the public demo can index.")

        try:
            embeddings = await EmbeddingClient(runtime).embed_texts(chunks)
        except EmbeddingConfigError as exc:
            raise HTTPException(status_code=503, detail=exc.reason) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail="Embedding service is unavailable. Check embedding settings and API credentials.",
            ) from exc

        repo = SupabaseRepo(runtime)

        storage_path = None
        if save_original:
            safe_name = (file.filename or "untitled").replace("/", "-")
            storage_path = f"uploads/{safe_name}"
            await repo.upload_original_file(
                storage_path=storage_path,
                content=content,
                content_type=file.content_type or "application/octet-stream",
            )

        document = await repo.create_document_with_chunks(
            title=(file.filename or "Untitled").rsplit(".", 1)[0],
            file_name=file.filename or "untitled",
            file_type=file_type,
            tags=[tag.strip() for tag in tags.split(",") if tag.strip()],
            chunks=chunks,
            embeddings=embeddings,
            storage_path=storage_path,
        )
        return DocumentSummary(**document)

    @app.delete("/api/documents/{document_id}", status_code=204)
    async def delete_document(document_id: str, runtime: RuntimeSettings = Depends(get_runtime)) -> None:
        repo = SupabaseRepo(runtime)
        await repo.delete_document(document_id)

    @app.post("/api/reset", status_code=204)
    async def reset_demo(runtime: RuntimeSettings = Depends(get_runtime)) -> None:
        repo = SupabaseRepo(runtime)
        await repo.reset_demo()

    @app.post("/api/ask", response_model=AskResponse)
    async def ask(
        request: AskRequest,
        runtime: RuntimeSettings = Depends(get_runtime),
    ) -> AskResponse:
        try:
            service = RagService(
                embeddings=EmbeddingClient(runtime),
                repo=SupabaseRepo(runtime),
                chat=ChatClient(runtime),
            )
            return await service.answer_question(request.question, request.match_count)
        except HTTPException:
            raise
        except Exception:
            logger.exception("rag_request_failed")
            raise HTTPException(status_code=503, detail="rag_service_unavailable")

    @app.post("/api/answers/{trace_id}/feedback", status_code=204)
    async def answer_feedback(
        trace_id: str,
        payload: FeedbackRequest,
        runtime: RuntimeSettings = Depends(get_runtime),
    ) -> None:
        try:
            uuid.UUID(trace_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="invalid_trace_id")
        try:
            await SupabaseRepo(runtime).save_feedback(trace_id, payload.model_dump())
        except Exception:
            logger.exception("answer_feedback_save_failed trace_id=%s", trace_id)
            raise HTTPException(status_code=503, detail="feedback_unavailable")

    return CORSMiddleware(
        app=app,
        allow_origins=settings.origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


app = create_app()
