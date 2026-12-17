from datetime import datetime

from pydantic import BaseModel, Field


class CanvasTokenConnectRequest(BaseModel):
    token: str = Field(..., min_length=1, max_length=2048)


class CanvasConnectOut(BaseModel):
    canvas_name: str
    course_count: int
    import_status: str
    message: str


class CanvasStatusOut(BaseModel):
    connected: bool
    token_status: str | None = None
    import_status: str = "idle"
    canvas_name: str | None = None
    last_import_at: datetime | None = None
