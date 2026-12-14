from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from agent import run_agent

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str
    history: list = []


@router.post("/")
async def chat(req: ChatRequest, request: Request):
    async def generate():
        try:
            # Stop working (and stop spending model tokens) once the browser
            # disconnects - i.e. the user pressed Stop or closed the tab.
            async for chunk in run_agent(req.message, req.history, is_cancelled=request.is_disconnected):
                yield chunk
        except Exception as e:
            yield f"\n__ERROR__:{str(e)}"

    return StreamingResponse(generate(), media_type="text/plain")
