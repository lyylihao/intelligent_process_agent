from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.agent.chain import PlatformAgent
from backend.agent.diff import pbom_diff, route_diff
from backend.agent.memory import ConversationMemory
from backend.agent.models import (
    CopilotSuggestRequest,
    CopilotSuggestResponse,
    GeneratePBOMRequest,
    GenerateRouteRequest,
    ProductSpec,
    RevisePBOMRequest,
    ReviseRouteRequest,
    SessionResponse,
    VersionsResponse,
)
from backend.agent.tools import spec_from_pbom
from backend.db.database import init_db
from backend.db.repo import PlatformRepository

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

repo = PlatformRepository()
memory = ConversationMemory(repo)
agent = PlatformAgent()
SESSION_SPEC_CACHE: dict[str, Any] = {}
SESSION_BOM_CACHE: dict[str, Any] = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="AI智能工艺平台", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/session", response_model=SessionResponse)
def create_session() -> SessionResponse:
    session_id = f"s-{uuid4().hex[:12]}"
    repo.create_session(session_id)
    return SessionResponse(session_id=session_id)


@app.post("/api/pbom/generate")
def generate_pbom(payload: GeneratePBOMRequest):
    repo.ensure_session(payload.session_id)
    try:
        pbom, design_bom, assumptions, used_llm = agent.generate_pbom_v1(
            design_bom_json=payload.design_bom_json,
            product_index=payload.product_index,
            line=payload.line,
            site=payload.site,
            constraints=payload.constraints,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PBOM 生成失败: {exc}") from exc

    latest_existing = repo.get_latest_pbom(payload.session_id)
    if latest_existing is not None:
        pbom.version = latest_existing.version + 1
        pbom.pbom_id = latest_existing.pbom_id
        pbom.change_log = pbom_diff(latest_existing, pbom)

    repo.save_pbom(payload.session_id, pbom)
    SESSION_BOM_CACHE[payload.session_id] = design_bom.model_dump()

    assistant_msg = f"已生成 PBOM v{pbom.version}，节点数 {len(pbom.nodes)}。"
    if assumptions:
        assistant_msg += " 假设: " + "；".join(assumptions[:3])
    if not used_llm:
        assistant_msg += "（规则引擎）"

    memory.update_summary(payload.session_id, "生成 PBOM", assistant_msg, llm=agent._llm)
    return pbom.model_dump()


@app.post("/api/pbom/revise")
def revise_pbom(payload: RevisePBOMRequest):
    repo.ensure_session(payload.session_id)
    latest = repo.get_latest_pbom(payload.session_id)
    if latest is None:
        raise HTTPException(status_code=404, detail="当前 session 尚未生成 PBOM")

    summary = repo.get_summary_text(payload.session_id)
    try:
        revised, used_llm = agent.revise_pbom(
            current_pbom=latest,
            instruction=payload.instruction,
            conversation_summary=summary,
            locked_nodes=payload.locked_nodes,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PBOM 修订失败: {exc}") from exc

    repo.save_pbom(payload.session_id, revised)
    assistant_msg = f"PBOM 更新至 v{revised.version}: {revised.change_log.summary}"
    if payload.locked_nodes:
        assistant_msg += "；已应用锁定节点"
    if not used_llm:
        assistant_msg += "（规则引擎）"
    memory.update_summary(payload.session_id, payload.instruction, assistant_msg, llm=agent._llm)
    return revised.model_dump()


@app.get("/api/pbom/latest")
def latest_pbom(session_id: str = Query(...)):
    pbom = repo.get_latest_pbom(session_id)
    if not pbom:
        raise HTTPException(status_code=404, detail="未找到 PBOM")
    return pbom.model_dump()


@app.get("/api/pbom/versions", response_model=VersionsResponse)
def pbom_versions(session_id: str = Query(...)):
    return VersionsResponse(versions=repo.get_pbom_versions(session_id))


@app.get("/api/pbom/version")
def pbom_version(session_id: str = Query(...), version: int = Query(..., ge=1)):
    pbom = repo.get_pbom_by_version(session_id, version)
    if not pbom:
        raise HTTPException(status_code=404, detail="未找到指定 PBOM 版本")
    return pbom.model_dump()


@app.get("/api/pbom/export")
def export_pbom(session_id: str = Query(...), version: int | None = Query(default=None)):
    pbom = repo.get_pbom_by_version(session_id, version) if version else repo.get_latest_pbom(session_id)
    if not pbom:
        raise HTTPException(status_code=404, detail="未找到可导出的 PBOM")
    content = json.dumps(pbom.model_dump(), ensure_ascii=False, indent=2)
    headers = {"Content-Disposition": f"attachment; filename=pbom_{session_id}_v{pbom.version}.json"}
    return Response(content=content, media_type="application/json", headers=headers)


@app.post("/api/route/generate")
def generate_route(payload: GenerateRouteRequest):
    repo.ensure_session(payload.session_id)
    pbom_json = payload.pbom_json
    spec_json = payload.spec_json

    if pbom_json is None and spec_json is None:
        latest_pbom = repo.get_latest_pbom(payload.session_id)
        if latest_pbom is not None:
            pbom_json = latest_pbom.model_dump()

    try:
        route, normalized_spec, assumptions, used_llm = agent.generate_route_v1(
            spec_json=spec_json,
            pbom_json=pbom_json,
            product_index=payload.product_index,
            missing_strategy=payload.missing_strategy,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"工艺生成失败: {exc}") from exc

    latest_existing = repo.get_latest_route(payload.session_id)
    if latest_existing is not None:
        route.version = latest_existing.version + 1
        route.route_id = latest_existing.route_id
        route.change_log = route_diff(latest_existing, route)

    repo.save_route(payload.session_id, route)
    SESSION_SPEC_CACHE[payload.session_id] = normalized_spec.model_dump()

    assistant_msg = f"已生成 Route v{route.version}，工序数 {len(route.operations)}。"
    if assumptions:
        assistant_msg += " 假设: " + "；".join(assumptions[:3])
    if not used_llm:
        assistant_msg += "（规则引擎）"
    memory.update_summary(payload.session_id, "生成 Route", assistant_msg, llm=agent._llm)
    return route.model_dump()


@app.post("/api/route/revise")
def revise_route(payload: ReviseRouteRequest):
    repo.ensure_session(payload.session_id)
    latest = repo.get_latest_route(payload.session_id)
    if latest is None:
        raise HTTPException(status_code=404, detail="当前 session 尚未生成 Route")

    spec_json = SESSION_SPEC_CACHE.get(payload.session_id)
    if spec_json:
        spec = ProductSpec.model_validate(spec_json)
    else:
        pbom_latest = repo.get_latest_pbom(payload.session_id)
        if pbom_latest:
            spec, _ = spec_from_pbom(pbom_latest)
        else:
            spec = ProductSpec.model_validate({"product": {"id": latest.product_id, "name": latest.title}})

    summary = repo.get_summary_text(payload.session_id)
    try:
        revised, used_llm = agent.revise_route(
            current_route=latest,
            instruction=payload.instruction,
            conversation_summary=summary,
            spec=spec,
            locked_ops=payload.locked_ops,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"工艺修订失败: {exc}") from exc

    repo.save_route(payload.session_id, revised)
    assistant_msg = f"Route 更新至 v{revised.version}: {revised.change_log.summary}"
    if payload.locked_ops:
        assistant_msg += "；已应用锁定工序"
    if not used_llm:
        assistant_msg += "（规则引擎）"
    memory.update_summary(payload.session_id, payload.instruction, assistant_msg, llm=agent._llm)
    return revised.model_dump()


@app.get("/api/route/latest")
def latest_route(session_id: str = Query(...)):
    route = repo.get_latest_route(session_id)
    if not route:
        raise HTTPException(status_code=404, detail="未找到 Route")
    return route.model_dump()


@app.get("/api/route/versions", response_model=VersionsResponse)
def route_versions(session_id: str = Query(...)):
    return VersionsResponse(versions=repo.get_route_versions(session_id))


@app.get("/api/route/version")
def route_version(session_id: str = Query(...), version: int = Query(..., ge=1)):
    route = repo.get_route_by_version(session_id, version)
    if not route:
        raise HTTPException(status_code=404, detail="未找到指定 Route 版本")
    return route.model_dump()


@app.get("/api/route/export")
def export_route(session_id: str = Query(...), version: int | None = Query(default=None)):
    route = repo.get_route_by_version(session_id, version) if version else repo.get_latest_route(session_id)
    if not route:
        raise HTTPException(status_code=404, detail="未找到可导出的 Route")
    content = json.dumps(route.model_dump(), ensure_ascii=False, indent=2)
    headers = {"Content-Disposition": f"attachment; filename=route_{session_id}_v{route.version}.json"}
    return Response(content=content, media_type="application/json", headers=headers)


@app.post("/api/copilot/suggest", response_model=CopilotSuggestResponse)
def copilot_suggest(payload: CopilotSuggestRequest):
    text = payload.text or ""
    if payload.mode == "route":
        suggestions = [
            "增加一道去毛刺",
            "增加一道清洗",
            "把热处理放到粗加工后、精加工前",
            "将机床优先选择 CNC 立加",
            "把精加工工时改为1.0",
        ]
        if "包装" in text:
            suggestions.append("增加一道包装")
    else:
        suggestions = [
            "把辅料归到包装段",
            "把某组件拆成两个过程件",
            "将某子件改为外协",
            "把总成节点归到装配段",
        ]
    return CopilotSuggestResponse(suggestions=suggestions)


@app.exception_handler(HTTPException)
async def http_exception_handler(_, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
