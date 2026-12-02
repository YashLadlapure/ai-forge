"""Import an uploaded file as an artifact. The file itself is not kept: only the extracted text."""

import uuid
from typing import get_args

from app.core.config import get_settings
from app.core.deps import AuthContext
from app.core.errors import AppError, bad_request
from app.rag.extract import ExtractionError, extract_text
from app.schemas.sdlc import ArtifactCreate, ArtifactOut, ArtifactType
from app.services import artifacts


def import_document(
    ctx: AuthContext,
    project_id: uuid.UUID,
    *,
    filename: str,
    data: bytes,
    type_: str,
    title: str | None,
    stage_key: str | None,
) -> ArtifactOut:
    if type_ not in get_args(ArtifactType):
        raise bad_request("Unknown artifact type", "invalid_type")
    if len(data) > get_settings().max_upload_bytes:
        raise AppError(413, "payload_too_large", "The file is too large")
    try:
        text = extract_text(filename, data)
    except ExtractionError as exc:
        raise bad_request(str(exc), "unreadable_document") from None
    name = (title or filename.rsplit(".", 1)[0]).strip()[:200] or "Document"
    if len(name) < 2:
        name = f"Document {name}"
    # Goes through the normal create path: edit permission, versioning, activity log.
    return artifacts.create(
        ctx, project_id, ArtifactCreate(type=type_, title=name, stage_key=stage_key, content=text)
    )
