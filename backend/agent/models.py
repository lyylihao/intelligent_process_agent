from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ScalarValue = str | int | float | bool | None


class ParamItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    value: ScalarValue = None
    unit: str | None = None


class MachineInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str
    model: str | None = None


class QCInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    checkpoints: list[str] = Field(default_factory=list)
    standards: list[str] = Field(default_factory=list)


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op_id: str
    sequence: int = Field(ge=1)
    name: str
    purpose: str
    machine: MachineInfo
    inputs: list[ParamItem] = Field(default_factory=list)
    outputs: list[ParamItem] = Field(default_factory=list)
    qc: QCInfo = Field(default_factory=QCInfo)
    dependencies: list[str] = Field(default_factory=list)
    notes: str = ""


class RouteDiffItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["add", "remove", "modify"]
    op_id: str
    detail: str


class RouteChangeLog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    diff: list[RouteDiffItem] = Field(default_factory=list)


class RouteModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route_id: str
    product_id: str
    version: int = Field(ge=1)
    title: str
    assumptions: list[str] = Field(default_factory=list)
    operations: list[Operation]
    change_log: RouteChangeLog

    @model_validator(mode="after")
    def validate_operations(self) -> "RouteModel":
        sequences = [op.sequence for op in self.operations]
        if sequences != sorted(sequences):
            raise ValueError("operations must be sorted by sequence")

        op_ids = [op.op_id for op in self.operations]
        if len(op_ids) != len(set(op_ids)):
            raise ValueError("op_id must be unique")

        valid_ids = set(op_ids)
        for op in self.operations:
            for dep in op.dependencies:
                if dep not in valid_ids:
                    raise ValueError(f"operation {op.op_id} has unknown dependency: {dep}")
        return self


class PBOMNodeAttributes(BaseModel):
    model_config = ConfigDict(extra="allow")

    material: str | None = None
    weight: float | int | None = None
    remarks: str | None = None


class PBOMNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_id: str
    parent_node_id: str | None = None
    part_no: str
    name: str
    spec: str | None = None
    qty: float = Field(ge=0)
    uom: str | None = None
    make_buy: Literal["make", "buy", "outsourcing", "unknown"] = "unknown"
    stage: Literal["prefab", "assembly", "packaging", "unknown"] = "unknown"
    attributes: PBOMNodeAttributes = Field(default_factory=PBOMNodeAttributes)


class PBOMValidationIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: Literal["error", "warn", "info"]
    code: str
    message: str
    node_id: str | None = None


class PBOMValidation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passed: bool
    issues: list[PBOMValidationIssue] = Field(default_factory=list)


class PBOMDiffItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["add", "remove", "modify", "move"]
    node_id: str
    detail: str


class PBOMChangeLog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    diff: list[PBOMDiffItem] = Field(default_factory=list)


class ProductionBOMModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pbom_id: str
    product_id: str
    version: int = Field(ge=1)
    title: str
    assumptions: list[str] = Field(default_factory=list)
    nodes: list[PBOMNode]
    validation: PBOMValidation
    change_log: PBOMChangeLog

    @model_validator(mode="after")
    def validate_nodes(self) -> "ProductionBOMModel":
        node_ids = [node.node_id for node in self.nodes]
        if len(node_ids) != len(set(node_ids)):
            raise ValueError("node_id must be unique")

        node_set = set(node_ids)
        for node in self.nodes:
            if node.parent_node_id and node.parent_node_id not in node_set:
                raise ValueError(f"node {node.node_id} has unknown parent {node.parent_node_id}")
            if node.parent_node_id == node.node_id:
                raise ValueError(f"node {node.node_id} parent cannot be itself")
        return self


class ProductInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str | None = None
    name: str | None = None
    material: str | None = None
    type: str | None = None
    weight: float | int | None = None
    size: str | None = None


class BlankInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    form: str | None = None
    dimensions: str | None = None


class RequirementsInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    tolerance: str | None = None
    roughness: str | None = None
    heat_treatment: str | None = None
    surface_treatment: str | None = None


class ResourcesInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    machines: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    fixtures: list[str] = Field(default_factory=list)


class ConstraintsInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    must_operations: list[str] = Field(default_factory=list)
    forbidden_operations: list[str] = Field(default_factory=list)
    preferred_machines: list[str] = Field(default_factory=list)


class ProductSpec(BaseModel):
    model_config = ConfigDict(extra="allow")

    product: ProductInfo = Field(default_factory=ProductInfo)
    blank: BlankInfo = Field(default_factory=BlankInfo)
    requirements: RequirementsInfo = Field(default_factory=RequirementsInfo)
    resources: ResourcesInfo = Field(default_factory=ResourcesInfo)
    constraints: ConstraintsInfo = Field(default_factory=ConstraintsInfo)
    pbom: dict[str, Any] | None = None


class DesignProductInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str | None = None
    name: str | None = None
    type: str | None = None


class DesignBOMNodeInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    node_id: str
    parent_node_id: str | None = None
    part_no: str
    name: str
    spec: str | None = None
    qty: float = Field(ge=0)
    uom: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class DesignBOMInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    product: DesignProductInfo = Field(default_factory=DesignProductInfo)
    nodes: list[DesignBOMNodeInput] = Field(default_factory=list)
    optional: dict[str, Any] = Field(default_factory=dict)


class GeneratePBOMRequest(BaseModel):
    session_id: str
    design_bom_json: dict[str, Any] | list[dict[str, Any]]
    product_index: int = Field(default=0, ge=0)
    line: str | None = None
    site: str | None = None
    constraints: dict[str, Any] = Field(default_factory=dict)


class RevisePBOMRequest(BaseModel):
    session_id: str
    instruction: str = Field(min_length=1)
    locked_nodes: list[str] = Field(default_factory=list)


class GenerateRouteRequest(BaseModel):
    session_id: str
    spec_json: dict[str, Any] | list[dict[str, Any]] | None = None
    pbom_json: dict[str, Any] | None = None
    product_index: int = Field(default=0, ge=0)
    missing_strategy: Literal["mark", "remove"] = "mark"


class ReviseRouteRequest(BaseModel):
    session_id: str
    instruction: str = Field(min_length=1)
    locked_ops: list[str] = Field(default_factory=list)


class SessionResponse(BaseModel):
    session_id: str


class VersionsResponse(BaseModel):
    versions: list[int]


class ErrorResponse(BaseModel):
    detail: str


class CopilotSuggestRequest(BaseModel):
    mode: Literal["route", "pbom"]
    text: str = ""


class CopilotSuggestResponse(BaseModel):
    suggestions: list[str]
