from __future__ import annotations

from backend.agent.models import DesignBOMInput, ProductSpec, ProductionBOMModel, RouteModel
from backend.agent.tools import (
    generate_pbom_from_design_bom,
    generate_route_from_spec,
    revise_pbom,
    revise_route,
)


def generate_pbom_fallback(
    design_bom: DesignBOMInput,
    version: int = 1,
    params: dict | None = None,
) -> ProductionBOMModel:
    return generate_pbom_from_design_bom(design_bom=design_bom, version=version, params=params or {})


def revise_pbom_fallback(
    pbom: ProductionBOMModel,
    instruction: str,
    conversation_summary: str,
    locked_nodes: list[str] | None = None,
) -> ProductionBOMModel:
    return revise_pbom(
        pbom=pbom,
        instruction=instruction,
        conversation_summary=conversation_summary,
        locked_nodes=locked_nodes,
    )


def generate_route_fallback(spec: ProductSpec, version: int = 1) -> RouteModel:
    return generate_route_from_spec(spec=spec, version=version)


def revise_route_fallback(
    route: RouteModel,
    instruction: str,
    conversation_summary: str,
    spec: ProductSpec | None = None,
    locked_ops: list[str] | None = None,
) -> RouteModel:
    return revise_route(
        route=route,
        instruction=instruction,
        conversation_summary=conversation_summary,
        spec=spec,
        locked_ops=locked_ops,
    )
