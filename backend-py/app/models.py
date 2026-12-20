from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Span(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    trace_id: str = Field(alias="traceId", min_length=1)
    span_id: str = Field(alias="spanId", min_length=1)
    parent_span_id: str | None = Field(alias="parentSpanId", default=None)
    service_id: str = Field(alias="serviceId", min_length=1)
    operation: str = Field(min_length=1)
    start_time: float = Field(alias="startTime")
    duration: float | None = None
    status: Literal["ok", "error"]
    metadata: dict[str, Any] | None = None


class IngestBody(BaseModel):
    spans: list[Span] = Field(min_length=1, max_length=500)
