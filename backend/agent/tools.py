from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

from backend.agent.models import (
    DesignBOMInput,
    PBOMNode,
    PBOMValidation,
    PBOMValidationIssue,
    ProductSpec,
    ProductionBOMModel,
    RouteModel,
)


def normalize_input_json(raw_json: Any) -> tuple[Any, list[str]]:
    errors: list[str] = []
    try:
        if isinstance(raw_json, (dict, list)):
            return raw_json, errors
        if isinstance(raw_json, bytes):
            raw_json = raw_json.decode("utf-8")
        if isinstance(raw_json, str):
            return json.loads(raw_json), errors
        errors.append("输入必须是 JSON 字符串、对象或对象数组")
        return {}, errors
    except Exception as exc:
        errors.append(f"JSON 解析失败: {exc}")
        return {}, errors


def load_material_json(path: str | None = None, upload: str | bytes | None = None) -> Any:
    if path:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    data, errors = normalize_input_json(upload)
    if errors:
        raise ValueError(";".join(errors))
    return data


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    return int(round(_safe_float(value, default)))


def _next_id(prefix: str, index: int) -> str:
    return f"{prefix}{index:04d}"


def _parent_map_from_levels(levels: list[int]) -> list[int | None]:
    parent_indices: list[int | None] = [None] * len(levels)
    stack: dict[int, int] = {}
    for idx, level in enumerate(levels):
        if level <= 0:
            parent_indices[idx] = None
        else:
            parent_indices[idx] = stack.get(level - 1)
        stack[level] = idx
        for deeper in list(stack.keys()):
            if deeper > level:
                stack.pop(deeper, None)
    return parent_indices


def _read_xls_sheet(path: str | Path, sheet_index: int = 0):
    try:
        import xlrd
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("读取 .xls 需要 xlrd 依赖，请先安装 xlrd") from exc

    workbook = xlrd.open_workbook(str(path))
    return workbook.sheet_by_index(sheet_index)


def convert_rd_bom_xls_to_design_json(
    rd_xls_path: str | Path,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Convert R&D BOM xls into JSON input used by /api/pbom/generate."""

    sheet = _read_xls_sheet(rd_xls_path, sheet_index=0)

    records: list[dict[str, Any]] = []
    for r in range(sheet.nrows):
        level = _safe_float(sheet.cell_value(r, 1), -1)
        part_no = str(sheet.cell_value(r, 2)).strip()
        name = str(sheet.cell_value(r, 5)).strip()
        qty = _safe_float(sheet.cell_value(r, 7), 0.0)
        if level < 0 or not part_no:
            continue
        records.append(
            {
                "level": _safe_int(level, 0),
                "part_no": part_no,
                "name": name or part_no,
                "qty": qty if qty > 0 else 1.0,
            }
        )

    if not records:
        raise ValueError("未在研发BOM中解析到有效数据")

    levels = [rec["level"] for rec in records]
    parent_indices = _parent_map_from_levels(levels)

    nodes: list[dict[str, Any]] = []
    for idx, rec in enumerate(records):
        node_id = _next_id("RDN", idx + 1)
        parent_node_id = _next_id("RDN", parent_indices[idx] + 1) if parent_indices[idx] is not None else None
        nodes.append(
            {
                "node_id": node_id,
                "parent_node_id": parent_node_id,
                "part_no": rec["part_no"],
                "name": rec["name"],
                "spec": None,
                "qty": rec["qty"],
                "uom": "pcs",
                "attributes": {},
            }
        )

    root = records[0]
    result = {
        "product": {
            "id": root["part_no"],
            "name": root["name"],
            "type": "from_rd_bom",
        },
        "nodes": nodes,
        "optional": {
            "source": "研发BOM",
            "note": "仅保留层级结构与数量",
        },
    }

    if output_path is not None:
        Path(output_path).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def convert_prod_bom_xls_to_structure_json(
    prod_xls_path: str | Path,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Extract production BOM structure template: level/part_no/name/qty."""

    sheet = _read_xls_sheet(prod_xls_path, sheet_index=0)

    rows: list[dict[str, Any]] = []
    for r in range(1, sheet.nrows):
        level = _safe_float(sheet.cell_value(r, 0), -1)
        part_no = str(sheet.cell_value(r, 1)).strip()
        name = str(sheet.cell_value(r, 2)).strip()
        qty = _safe_float(sheet.cell_value(r, 3), 0.0)
        if level < 0 or not part_no:
            continue
        rows.append(
            {
                "level": _safe_int(level, 0),
                "part_no": part_no,
                "name": name or part_no,
                "qty": qty if qty > 0 else 1.0,
            }
        )

    if not rows:
        raise ValueError("未在生产BOM中解析到有效结构")

    result = {
        "template_name": "production_bom_structure",
        "nodes": rows,
    }
    if output_path is not None:
        Path(output_path).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def normalize_spec(spec_json: dict[str, Any] | list[dict[str, Any]], product_index: int = 0) -> tuple[ProductSpec, list[str]]:
    assumptions: list[str] = []

    if isinstance(spec_json, list):
        if not spec_json:
            raise ValueError("输入 JSON 数组为空")
        if product_index >= len(spec_json):
            raise ValueError(f"product_index 超出范围（最大 {len(spec_json) - 1}）")
        raw = spec_json[product_index]
        assumptions.append(f"从数组输入中选择第 {product_index} 个产品")
    elif isinstance(spec_json, dict):
        raw = spec_json
    else:
        raise ValueError("spec_json 必须是对象或对象数组")

    spec = ProductSpec.model_validate(raw)

    if not spec.product.id:
        spec.product.id = f"P-{uuid4().hex[:8]}"
        assumptions.append("产品缺少 id，已自动生成")

    if not spec.product.type:
        spec.product.type = "unknown"
        assumptions.append("产品类型未知，按通用模板生成")

    if not spec.product.material:
        spec.product.material = "unknown"
        assumptions.append("材料未提供，按通用切削参数处理")

    if not spec.product.name:
        spec.product.name = f"{spec.product.type}-{spec.product.id}"

    if not spec.resources.machines:
        spec.resources.machines = ["通用加工中心"]

    return spec, assumptions


def normalize_design_bom(
    design_bom_json: dict[str, Any] | list[dict[str, Any]],
    product_index: int = 0,
) -> tuple[DesignBOMInput, list[str]]:
    assumptions: list[str] = []
    if isinstance(design_bom_json, list):
        if not design_bom_json:
            raise ValueError("设计BOM数组为空")
        if product_index >= len(design_bom_json):
            raise ValueError(f"product_index 超出范围（最大 {len(design_bom_json) - 1}）")
        raw = design_bom_json[product_index]
        assumptions.append(f"从数组输入中选择第 {product_index} 个BOM")
    elif isinstance(design_bom_json, dict):
        raw = design_bom_json
    else:
        raise ValueError("design_bom_json 必须是对象或对象数组")

    bom = DesignBOMInput.model_validate(raw)
    if not bom.product.id:
        bom.product.id = f"P-{uuid4().hex[:8]}"
        assumptions.append("product.id 缺失，已自动生成")
    if not bom.product.name:
        bom.product.name = f"BOM-{bom.product.id}"

    if not bom.nodes:
        raise ValueError("设计BOM nodes 为空")

    return bom, assumptions


def _infer_stage(name: str, part_no: str, attributes: dict[str, Any]) -> str:
    text = f"{name} {part_no} {json.dumps(attributes, ensure_ascii=False)}".lower()
    if any(k in text for k in ["包装", "纸箱", "箱", "袋", "标签", "包材", "pack", "label"]):
        return "packaging"
    if any(k in text for k in ["装配", "总成", "组件", "assembly", "assy"]):
        return "assembly"
    if any(k in text for k in ["毛坯", "板材", "棒材", "机加", "预制", "prefab"]):
        return "prefab"
    return "prefab"


def _infer_make_buy(name: str, part_no: str, attributes: dict[str, Any]) -> str:
    text = f"{name} {part_no} {json.dumps(attributes, ensure_ascii=False)}".lower()
    if any(k in text for k in ["外协", "outsource", "电镀", "热处理(外)"]):
        return "outsourcing"
    if any(k in text for k in ["标准件", "螺钉", "螺母", "轴承", "buy", "采购"]):
        return "buy"
    if any(k in text for k in ["自制", "机加工", "焊接", "make"]):
        return "make"
    return "unknown"


def pbom_validate(pbom: ProductionBOMModel) -> PBOMValidation:
    issues: list[PBOMValidationIssue] = []
    node_ids = {node.node_id for node in pbom.nodes}

    roots = [node for node in pbom.nodes if node.parent_node_id is None]
    if not roots:
        issues.append(PBOMValidationIssue(level="error", code="NO_ROOT", message="未找到根节点", node_id=None))

    for node in pbom.nodes:
        if node.parent_node_id and node.parent_node_id not in node_ids:
            issues.append(
                PBOMValidationIssue(
                    level="error",
                    code="PARENT_NOT_FOUND",
                    message=f"父节点不存在: {node.parent_node_id}",
                    node_id=node.node_id,
                )
            )
        if node.stage == "unknown":
            issues.append(
                PBOMValidationIssue(
                    level="warn",
                    code="UNKNOWN_STAGE",
                    message="未识别所属工序段，建议人工确认",
                    node_id=node.node_id,
                )
            )
        if node.qty == 0:
            issues.append(
                PBOMValidationIssue(
                    level="warn",
                    code="ZERO_QTY",
                    message="数量为 0，建议确认",
                    node_id=node.node_id,
                )
            )

    graph = {n.node_id: n.parent_node_id for n in pbom.nodes}
    for node_id in graph:
        seen = set()
        cur = node_id
        while cur is not None:
            if cur in seen:
                issues.append(
                    PBOMValidationIssue(
                        level="error",
                        code="CYCLE",
                        message="检测到层级循环依赖",
                        node_id=node_id,
                    )
                )
                break
            seen.add(cur)
            cur = graph.get(cur)

    passed = not any(issue.level == "error" for issue in issues)
    return PBOMValidation(passed=passed, issues=issues)


def _build_pbom_nodes_from_design(design_bom: DesignBOMInput) -> list[PBOMNode]:
    return [
        PBOMNode(
            node_id=item.node_id,
            parent_node_id=item.parent_node_id,
            part_no=item.part_no,
            name=item.name,
            spec=item.spec,
            qty=item.qty,
            uom=item.uom,
            make_buy=_infer_make_buy(item.name, item.part_no, item.attributes or {}),
            stage=_infer_stage(item.name, item.part_no, item.attributes or {}),
            attributes={
                "material": (item.attributes or {}).get("material"),
                "weight": (item.attributes or {}).get("weight"),
                "remarks": (item.attributes or {}).get("remarks"),
            },
        )
        for item in design_bom.nodes
    ]


def _default_template_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "prod_bom_structure.json"


def _load_structure_template(params: dict[str, Any]) -> list[dict[str, Any]]:
    template_nodes = params.get("structure_template_nodes")
    if isinstance(template_nodes, list) and template_nodes:
        return template_nodes

    path_str = params.get("structure_template_path")
    if path_str:
        p = Path(path_str)
        if p.exists():
            payload = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(payload, dict) and isinstance(payload.get("nodes"), list):
                return payload["nodes"]

    default_path = _default_template_path()
    if default_path.exists():
        payload = json.loads(default_path.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and isinstance(payload.get("nodes"), list):
            return payload["nodes"]

    return []


def _build_pbom_nodes_by_template(
    design_bom: DesignBOMInput,
    template_rows: list[dict[str, Any]],
    append_unmatched: bool = True,
) -> tuple[list[PBOMNode], list[str], list[str]]:
    rd_qty_by_code: dict[str, float] = {}
    rd_name_by_code: dict[str, str] = {}
    rd_parent_by_code: dict[str, str | None] = {}

    rd_node_map = {node.node_id: node for node in design_bom.nodes}
    for node in design_bom.nodes:
        rd_qty_by_code[node.part_no] = rd_qty_by_code.get(node.part_no, 0.0) + float(node.qty)
        rd_name_by_code.setdefault(node.part_no, node.name)
        if node.parent_node_id:
            parent = rd_node_map.get(node.parent_node_id)
            rd_parent_by_code.setdefault(node.part_no, parent.part_no if parent else None)
        else:
            rd_parent_by_code.setdefault(node.part_no, None)

    used_codes: set[str] = set()
    assumptions: list[str] = ["PBOM层级优先采用生产BOM模板结构"]

    levels = [_safe_int(row.get("level", 0), 0) for row in template_rows]
    parent_idx = _parent_map_from_levels(levels)

    nodes: list[PBOMNode] = []
    idx_to_id: dict[int, str] = {}
    code_to_first_id: dict[str, str] = {}

    for i, row in enumerate(template_rows):
        part_no = str(row.get("part_no", "")).strip()
        if not part_no:
            continue
        name = str(row.get("name", "")).strip() or part_no
        qty_tpl = _safe_float(row.get("qty", 1.0), 1.0)
        qty = rd_qty_by_code.get(part_no, qty_tpl)

        node_id = _next_id("N", len(nodes) + 1)
        parent_node_id = idx_to_id.get(parent_idx[i]) if parent_idx[i] is not None else None

        node = PBOMNode(
            node_id=node_id,
            parent_node_id=parent_node_id,
            part_no=part_no,
            name=name,
            spec=None,
            qty=qty,
            uom="pcs",
            make_buy=_infer_make_buy(name, part_no, {}),
            stage=_infer_stage(name, part_no, {}),
            attributes={
                "material": None,
                "weight": None,
                "remarks": "qty来自研发BOM" if part_no in rd_qty_by_code else "qty来自生产BOM模板",
            },
        )
        nodes.append(node)
        idx_to_id[i] = node_id
        used_codes.add(part_no)
        code_to_first_id.setdefault(part_no, node_id)

    unmatched_codes = [c for c in rd_qty_by_code if c not in used_codes]
    if unmatched_codes:
        assumptions.append(f"有 {len(unmatched_codes)} 个研发BOM物料在生产模板中未命中")

    if append_unmatched and unmatched_codes:
        root_id = nodes[0].node_id if nodes else None
        for code in unmatched_codes:
            rd_name = rd_name_by_code.get(code, code)
            parent_code = rd_parent_by_code.get(code)
            parent_id = code_to_first_id.get(parent_code, root_id)
            nodes.append(
                PBOMNode(
                    node_id=_next_id("N", len(nodes) + 1),
                    parent_node_id=parent_id,
                    part_no=code,
                    name=rd_name,
                    spec=None,
                    qty=rd_qty_by_code.get(code, 1.0),
                    uom="pcs",
                    make_buy=_infer_make_buy(rd_name, code, {}),
                    stage=_infer_stage(rd_name, code, {}),
                    attributes={
                        "material": None,
                        "weight": None,
                        "remarks": "研发BOM新增，未在生产模板命中",
                    },
                )
            )

    return nodes, assumptions, unmatched_codes


def generate_pbom_from_design_bom(
    design_bom: DesignBOMInput,
    params: dict[str, Any] | None = None,
    pbom_id: str | None = None,
    version: int = 1,
) -> ProductionBOMModel:
    params = params or {}
    line = params.get("line")
    site = params.get("site")

    template_rows = _load_structure_template(params)
    assumptions = ["仅考虑BOM层级结构与数量进行转换"]

    if template_rows:
        nodes, template_assumptions, unmatched = _build_pbom_nodes_by_template(
            design_bom,
            template_rows,
            append_unmatched=True,
        )
        assumptions.extend(template_assumptions)
        if unmatched:
            assumptions.append("未命中项已追加到输出末尾")
    else:
        nodes = _build_pbom_nodes_from_design(design_bom)
        assumptions.append("未提供生产BOM模板，按研发BOM原始层级生成")

    if line:
        assumptions.append(f"产线参数: {line}")
    if site:
        assumptions.append(f"站点参数: {site}")

    pbom = ProductionBOMModel(
        pbom_id=pbom_id or f"PBOM-{uuid4().hex[:10]}",
        product_id=design_bom.product.id or "unknown",
        version=version,
        title=f"{design_bom.product.name} 生产BOM",
        assumptions=assumptions,
        nodes=nodes,
        validation={"passed": True, "issues": []},
        change_log={"summary": "初始化", "diff": []},
    )
    pbom.validation = pbom_validate(pbom)
    return pbom


def _next_node_id(existing: list[dict[str, Any]]) -> str:
    used = {n.get("node_id", "") for n in existing}
    i = 1
    while True:
        nid = f"N{i:03d}"
        if nid not in used:
            return nid
        i += 1


def revise_pbom(
    pbom: ProductionBOMModel,
    instruction: str,
    conversation_summary: str,
    locked_nodes: list[str] | None = None,
) -> ProductionBOMModel:
    del conversation_summary
    locked = set(locked_nodes or [])
    nodes = [n.model_dump() for n in pbom.nodes]
    notes: list[str] = []

    def find_by_token(token: str) -> list[dict[str, Any]]:
        token = token.strip()
        if not token:
            return []
        return [n for n in nodes if token in n["name"] or token in n["part_no"] or token in n["node_id"]]

    stage_map = {"预制": "prefab", "装配": "assembly", "包装": "packaging"}
    stage_match = re.search(r"把(.+?)归到(预制|装配|包装)段", instruction)
    if stage_match:
        token, stage_zh = stage_match.groups()
        target_stage = stage_map[stage_zh]
        for node in find_by_token(token):
            if node["node_id"] in locked:
                notes.append(f"{node['node_id']} 已锁定，未调整 stage")
                continue
            node["stage"] = target_stage
            notes.append(f"{node['name']} -> {target_stage}")

    for pattern, mk, label in [
        (r"把(.+?)改(?:为)?外协", "outsourcing", "外协"),
        (r"把(.+?)改(?:为)?采购", "buy", "采购"),
        (r"把(.+?)改(?:为)?自制", "make", "自制"),
    ]:
        m = re.search(pattern, instruction)
        if not m:
            continue
        token = m.group(1)
        for node in find_by_token(token):
            if node["node_id"] in locked:
                notes.append(f"{node['node_id']} 已锁定，未调整 make_buy")
                continue
            node["make_buy"] = mk
            notes.append(f"{node['name']} -> {label}")

    split_match = re.search(r"把(.+?)拆成两个过程件", instruction)
    if split_match:
        token = split_match.group(1)
        target = next((n for n in nodes if token in n["name"] or token in n["part_no"]), None)
        if target:
            if target["node_id"] in locked:
                notes.append(f"{target['node_id']} 已锁定，无法拆分")
            else:
                nodes = [n for n in nodes if n["node_id"] != target["node_id"]]
                q1 = round(float(target["qty"]) / 2, 3)
                q2 = round(float(target["qty"]) - q1, 3)
                a = copy.deepcopy(target)
                b = copy.deepcopy(target)
                a["node_id"] = _next_node_id(nodes)
                b["node_id"] = _next_node_id(nodes + [a])
                a["name"] = f"{target['name']}-过程件A"
                b["name"] = f"{target['name']}-过程件B"
                a["qty"] = q1
                b["qty"] = q2
                nodes.extend([a, b])
                notes.append(f"已将 {target['name']} 拆分为两个过程件")

    del_match = re.search(r"删除(?:节点)?(.+)", instruction)
    if del_match:
        token = del_match.group(1).strip()
        remained = []
        removed = 0
        remove_ids: set[str] = set()
        for n in nodes:
            if token in n["name"] or token in n["part_no"]:
                if n["node_id"] in locked:
                    remained.append(n)
                    notes.append(f"{n['node_id']} 已锁定，无法删除")
                else:
                    remove_ids.add(n["node_id"])
                    removed += 1
            else:
                remained.append(n)
        if remove_ids:
            nodes = [n for n in remained if n.get("parent_node_id") not in remove_ids]
            notes.append(f"删除节点 {removed} 个，并移除其直接子节点")

    if not nodes:
        nodes.append(
            {
                "node_id": "N001",
                "parent_node_id": None,
                "part_no": "AUTO-ROOT",
                "name": "自动恢复根节点",
                "spec": None,
                "qty": 1,
                "uom": "set",
                "make_buy": "unknown",
                "stage": "assembly",
                "attributes": {"material": None, "weight": None, "remarks": "自动补齐"},
            }
        )

    revised = ProductionBOMModel(
        pbom_id=pbom.pbom_id,
        product_id=pbom.product_id,
        version=pbom.version + 1,
        title=pbom.title,
        assumptions=(pbom.assumptions + (["本轮调整: " + "；".join(notes)] if notes else []))[-15:],
        nodes=[PBOMNode.model_validate(n) for n in nodes],
        validation={"passed": True, "issues": []},
        change_log=pbom.change_log,
    )
    revised.validation = pbom_validate(revised)
    return revised


def _next_op_id(existing: list[dict[str, Any]]) -> str:
    ids = [op.get("op_id", "") for op in existing]
    used = set()
    for oid in ids:
        m = re.match(r"OP(\d+)", oid)
        if m:
            used.add(int(m.group(1)))
    n = 10
    while n in used:
        n += 10
    return f"OP{n:03d}"


def _ensure_route_dependencies(ops: list[dict[str, Any]]) -> None:
    previous = None
    for i, op in enumerate(ops):
        op["sequence"] = (i + 1) * 10
        op["dependencies"] = [previous] if previous else []
        previous = op["op_id"]


def _op_template(op_id: str, sequence: int, name: str, purpose: str, machine_type: str, notes: str = "") -> dict[str, Any]:
    return {
        "op_id": op_id,
        "sequence": sequence,
        "name": name,
        "purpose": purpose,
        "machine": {"type": machine_type, "model": None},
        "inputs": [],
        "outputs": [],
        "qc": {"checkpoints": [], "standards": []},
        "dependencies": [],
        "notes": notes,
    }


def _default_machine(spec: ProductSpec) -> str:
    if spec.constraints.preferred_machines:
        return spec.constraints.preferred_machines[0]
    if spec.resources.machines:
        return spec.resources.machines[0]
    return "通用加工中心"


def _estimate_hours(op_name: str) -> float:
    mapping = {
        "下料/备料": 0.5,
        "粗加工": 1.5,
        "热处理": 3.0,
        "精加工": 1.2,
        "装配": 1.8,
        "包装": 0.4,
        "终检": 0.6,
        "去毛刺": 0.3,
    }
    for key, val in mapping.items():
        if key in op_name:
            return val
    return 0.8


def spec_from_pbom(pbom: ProductionBOMModel) -> tuple[ProductSpec, list[str]]:
    stage_set = {n.stage for n in pbom.nodes}
    constraints = {"must_operations": [], "forbidden_operations": [], "preferred_machines": []}
    if "assembly" in stage_set:
        constraints["must_operations"].append("装配")
    if "packaging" in stage_set:
        constraints["must_operations"].append("包装")

    spec = ProductSpec.model_validate(
        {
            "product": {"id": pbom.product_id, "name": pbom.title, "type": "from_pbom", "material": "mixed"},
            "resources": {"machines": ["CNC立式加工中心", "装配工位", "包装工位"]},
            "constraints": constraints,
            "pbom": pbom.model_dump(),
        }
    )
    assumptions = ["根据 PBOM 节点 stage 自动推断装配/包装工序"]
    return spec, assumptions


def generate_route_from_spec(
    spec: ProductSpec,
    route_id: str | None = None,
    version: int = 1,
    missing_strategy: str = "mark",
) -> RouteModel:
    machine = _default_machine(spec)
    ops: list[dict[str, Any]] = []

    ops.append(_op_template("OP010", 10, "下料/备料", "准备毛坯并建立基准", "锯床/下料机", "依据毛坯形式准备"))
    ops.append(_op_template("OP020", 20, "粗加工", "去除大部分余量", machine, "保留精加工余量"))

    if spec.requirements.heat_treatment:
        ops.append(_op_template("OP030", 30, "热处理", "获得目标组织与硬度", "热处理炉", spec.requirements.heat_treatment or ""))

    ops.append(_op_template("OP040", 40, "精加工", "达到尺寸与粗糙度要求", machine, f"公差 {spec.requirements.tolerance or '按图纸'}"))

    must_ops = spec.constraints.must_operations or []
    for name in must_ops:
        if all(name != op["name"] for op in ops):
            note = "来自 must_operations"
            if missing_strategy == "mark":
                note += "；若缺工艺卡需待补充"
            ops.append(_op_template(_next_op_id(ops), 0, name, f"按约束新增工序: {name}", machine, note))

    if spec.requirements.surface_treatment:
        ops.append(
            _op_template("OP050", 50, "表面处理", "提升耐蚀/耐磨性", "表面处理线", spec.requirements.surface_treatment)
        )

    if all(op["name"] != "去毛刺" for op in ops):
        ops.append(_op_template(_next_op_id(ops), 0, "去毛刺", "去除边缘毛刺", "手工工位", "标准工艺块"))
    if all(op["name"] != "终检" for op in ops):
        ops.append(_op_template(_next_op_id(ops), 0, "终检", "确认质量要求", "三坐标/检验工位", "出具检验记录"))

    forbidden = set(spec.constraints.forbidden_operations or [])
    if forbidden:
        ops = [op for op in ops if op["name"] not in forbidden]

    _ensure_route_dependencies(ops)

    for op in ops:
        op["outputs"].append({"name": "predicted_hours", "value": _estimate_hours(op["name"]), "unit": "h"})

    assumptions = [
        f"材料: {spec.product.material}",
        f"类型: {spec.product.type}",
        "资源匹配规则优先，工时按规则库估算",
    ]

    return RouteModel(
        route_id=route_id or f"R-{uuid4().hex[:10]}",
        product_id=spec.product.id or "unknown",
        version=version,
        title=f"{spec.product.name} 工艺路线",
        assumptions=assumptions,
        operations=ops,
        change_log={"summary": "初始化", "diff": []},
    )


def revise_route(
    route: RouteModel,
    instruction: str,
    conversation_summary: str,
    spec: ProductSpec | None = None,
    locked_ops: list[str] | None = None,
) -> RouteModel:
    del conversation_summary
    if spec is None:
        spec = ProductSpec()

    locked = set(locked_ops or [])
    ops = [op.model_dump() for op in route.operations]
    notes: list[str] = []

    def find_index_by_name(keyword: str) -> int | None:
        for idx, op in enumerate(ops):
            if keyword in op["name"]:
                return idx
        return None

    add_match = re.search(r"增加一道([\u4e00-\u9fa5A-Za-z0-9_\-/]+)", instruction)
    if add_match:
        name = add_match.group(1).strip()
        if all(op["name"] != name for op in ops):
            new_op = _op_template(_next_op_id(ops), 0, name, f"根据指令新增工序: {name}", _default_machine(spec), "用户指令新增")
            end_idx = find_index_by_name("终检")
            if end_idx is None:
                ops.append(new_op)
            else:
                ops.insert(end_idx, new_op)
            notes.append(f"新增工序 {name}")

    if "热处理" in instruction and ("粗加工后" in instruction or "精加工前" in instruction):
        heat_idx = find_index_by_name("热处理")
        rough_idx = find_index_by_name("粗加工")
        finish_idx = find_index_by_name("精加工")
        if heat_idx is not None and rough_idx is not None and finish_idx is not None:
            if ops[heat_idx]["op_id"] in locked:
                notes.append(f"{ops[heat_idx]['op_id']} 已锁定，未移动")
            else:
                heat_op = ops.pop(heat_idx)
                if heat_idx < finish_idx:
                    finish_idx -= 1
                target_idx = min(max(rough_idx + 1, 0), finish_idx)
                ops.insert(target_idx, heat_op)
                notes.append("热处理移动到粗加工后、精加工前")

    if any(token in instruction.upper() for token in ["CNC", "VMC", "HMC"]) or "立加" in instruction:
        for op in ops:
            if op["op_id"] in locked:
                continue
            if op["name"] in {"粗加工", "精加工"}:
                op["machine"]["type"] = "CNC立式加工中心"
        notes.append("粗加工/精加工机床调整为 CNC 立加")

    hour_match = re.search(r"把(.+?)工时改为([0-9]+(?:\.[0-9]+)?)", instruction)
    if hour_match:
        token, val_text = hour_match.groups()
        val = float(val_text)
        for op in ops:
            if token in op["name"] and op["op_id"] not in locked:
                found = False
                for output in op["outputs"]:
                    if output["name"] == "predicted_hours":
                        output["value"] = val
                        found = True
                        break
                if not found:
                    op["outputs"].append({"name": "predicted_hours", "value": val, "unit": "h"})
                notes.append(f"{op['name']} 工时改为 {val}h")

    delete_match = re.search(r"删除(?:一道)?([\u4e00-\u9fa5A-Za-z0-9_\-/]+)", instruction)
    if delete_match:
        token = delete_match.group(1).strip()
        kept = []
        removed = 0
        for op in ops:
            if token in op["name"]:
                if op["op_id"] in locked:
                    kept.append(op)
                    notes.append(f"{op['op_id']} 已锁定，无法删除")
                else:
                    removed += 1
            else:
                kept.append(op)
        if removed:
            ops = kept
            notes.append(f"删除工序 {removed} 个")

    if not any(op["name"] == "终检" for op in ops):
        ops.append(_op_template(_next_op_id(ops), 0, "终检", "最终质量检验", "检验工位", "自动补齐"))

    _ensure_route_dependencies(ops)

    revised = RouteModel(
        route_id=route.route_id,
        product_id=route.product_id,
        version=route.version + 1,
        title=route.title,
        assumptions=(route.assumptions + (["本轮调整: " + "；".join(notes)] if notes else []))[-15:],
        operations=ops,
        change_log=route.change_log,
    )
    return revised


def route_to_brief(route: RouteModel) -> str:
    return "\n".join([f"{op.sequence}. {op.name}({op.op_id})" for op in route.operations])


def pbom_to_brief(pbom: ProductionBOMModel) -> str:
    return "\n".join([f"{n.node_id} {n.name} [{n.stage}/{n.make_buy}]" for n in pbom.nodes])


def conversation_summarize(messages: list[dict[str, str]], keep_last: int = 8) -> str:
    tail = messages[-keep_last:]
    lines = [f"{m.get('role', 'unknown')}: {m.get('content', '')[:160]}" for m in tail]
    text = "\n".join(lines)
    return text[-1200:]
