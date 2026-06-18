from typing import Any, Dict

from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.sim.db import create_record, delete_record, get_record, init_db, list_records, update_record
from backend.sim.scenario import list_scenario_templates, load_scenario
from backend.sim.websocket import stream_simulation


app = FastAPI(title="艇机协同海峡巡逻拦截与效能评估原型软件")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RecordPayload(BaseModel):
    name: str | None = None
    notes: str | None = ""
    metrics: Dict[str, Any] = Field(default_factory=dict)
    params: Dict[str, Any] = Field(default_factory=dict)
    finalFrame: Dict[str, Any] = Field(default_factory=dict)


@app.on_event("startup")
async def startup():
    init_db()


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/api/scenarios")
async def scenarios():
    return list_scenario_templates()


@app.get("/api/scenario")
async def scenario(template: str = "strait_blockade"):
    return load_scenario(template_id=template)


@app.get("/api/records")
async def records():
    return list_records()


@app.post("/api/records")
async def add_record(payload: RecordPayload):
    return create_record(payload.model_dump())


@app.get("/api/records/{record_id}")
async def record(record_id: int):
    item = get_record(record_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Record not found")
    return item


@app.put("/api/records/{record_id}")
async def edit_record(record_id: int, payload: RecordPayload):
    item = update_record(record_id, payload.model_dump(exclude_unset=True))
    if item is None:
        raise HTTPException(status_code=404, detail="Record not found")
    return item


@app.delete("/api/records/{record_id}")
async def remove_record(record_id: int):
    if not delete_record(record_id):
        raise HTTPException(status_code=404, detail="Record not found")
    return {"deleted": True}


@app.websocket("/ws/simulation")
async def simulation_socket(websocket: WebSocket):
    await stream_simulation(websocket)
