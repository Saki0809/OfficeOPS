from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.agents.supervisor import supervisor_agent
from app.config import get_settings
from app.middleware.auth import get_current_user
from app.schemas.models import AgentChatRequest, AuthUser, SpeakRequest
from app.services.db_service import db_service
from app.services.sarvam_service import SarvamServiceError, sarvam_service

router = APIRouter(prefix="/api", tags=["Voice & Agent"])


@router.post("/voice/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    language_code: str = Form(default="auto"),
    mode: str = Form(default="codemix"),
    user: AuthUser = Depends(get_current_user),
):
    settings = get_settings()
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Audio file is empty.")
    max_bytes = settings.max_audio_mb * 1024 * 1024
    if len(audio_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Audio exceeds maximum allowed size of {settings.max_audio_mb} MB.",
        )

    lang = None if language_code == "auto" else language_code
    try:
        result = await sarvam_service.transcribe(
            audio_bytes=audio_bytes,
            filename=file.filename or "recording.webm",
            content_type=file.content_type or "audio/webm",
            language_code=lang,
            mode=mode,
        )
        return result
    except SarvamServiceError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/voice/speak")
async def speak_text(payload: SpeakRequest, user: AuthUser = Depends(get_current_user)):
    try:
        return await sarvam_service.synthesize_speech(
            text=payload.text,
            language_code=payload.language_code,
            speaker=payload.speaker,
            pace=payload.pace,
        )
    except SarvamServiceError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/agent/chat")
async def agent_chat(payload: AgentChatRequest, user: AuthUser = Depends(get_current_user)):
    result = await supervisor_agent.handle_message(
        user=user,
        message=payload.message,
        conversation_id=payload.conversation_id,
        preferred_language=payload.language,
        confirm_action=payload.confirm_action,
        pending_action_id=payload.pending_action_id,
        include_tts=payload.include_tts,
    )
    if not result.get("ok"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=result.get("error", "Agent error"))
    return result


@router.get("/agent/conversations")
def list_conversations(user: AuthUser = Depends(get_current_user)):
    if user.role == "admin":
        convs = db_service.list_rows("conversations", order_by="updated_at", desc=True)
    else:
        convs = db_service.list_rows("conversations", {"employee_id": user.employee_id}, order_by="updated_at", desc=True)
    return {"conversations": convs}


@router.get("/agent/conversations/{conversation_id}/messages")
def get_conversation_messages(conversation_id: str, user: AuthUser = Depends(get_current_user)):
    conv = db_service.get_by_id("conversations", conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if user.role != "admin" and conv.get("employee_id") != user.employee_id:
        raise HTTPException(status_code=403, detail="Access denied")
    msgs = db_service.list_rows("conversation_messages", {"conversation_id": conversation_id}, order_by="created_at")
    return {"conversation": conv, "messages": msgs}


@router.post("/agent/conversations/{conversation_id}/end")
def end_conversation(conversation_id: str, user: AuthUser = Depends(get_current_user)):
    conv = db_service.get_by_id("conversations", conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if user.role != "admin" and conv.get("employee_id") != user.employee_id:
        raise HTTPException(status_code=403, detail="Access denied")
    updated = db_service.update_row("conversations", conversation_id, {"status": "ended"})
    return {"ok": True, "conversation": updated}
