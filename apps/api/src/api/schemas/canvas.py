from datetime import datetime

from pydantic import BaseModel


class CanvasStatusOut(BaseModel):
    connected: bool
    token_status: str | None = None
    import_status: str = "idle"
    canvas_name: str | None = None
    last_import_at: datetime | None = None
