from backend.agent.diff import pbom_diff, route_diff
from backend.agent.models import ProductionBOMModel, RouteModel


def _route(version: int, names: list[str]) -> RouteModel:
    ops = []
    for i, name in enumerate(names, start=1):
        op_id = f"OP{i * 10:03d}"
        deps = [f"OP{(i - 1) * 10:03d}"] if i > 1 else []
        ops.append(
            {
                "op_id": op_id,
                "sequence": i * 10,
                "name": name,
                "purpose": name,
                "machine": {"type": "CNC", "model": None},
                "inputs": [],
                "outputs": [],
                "qc": {"checkpoints": [], "standards": []},
                "dependencies": deps,
                "notes": "",
            }
        )
    return RouteModel.model_validate(
        {
            "route_id": "R-1",
            "product_id": "P-1",
            "version": version,
            "title": "T",
            "assumptions": [],
            "operations": ops,
            "change_log": {"summary": "", "diff": []},
        }
    )


def _pbom(version: int) -> ProductionBOMModel:
    return ProductionBOMModel.model_validate(
        {
            "pbom_id": "PB-1",
            "product_id": "P-1",
            "version": version,
            "title": "B",
            "assumptions": [],
            "nodes": [
                {
                    "node_id": "N001",
                    "parent_node_id": None,
                    "part_no": "ASSY-1",
                    "name": "总成",
                    "spec": None,
                    "qty": 1,
                    "uom": "set",
                    "make_buy": "make",
                    "stage": "assembly",
                    "attributes": {"material": None, "weight": None, "remarks": None},
                },
                {
                    "node_id": "N002",
                    "parent_node_id": "N001",
                    "part_no": "MAT-1",
                    "name": "箱体毛坯",
                    "spec": None,
                    "qty": 1,
                    "uom": "pcs",
                    "make_buy": "make",
                    "stage": "prefab",
                    "attributes": {"material": "HT250", "weight": None, "remarks": None},
                },
            ],
            "validation": {"passed": True, "issues": []},
            "change_log": {"summary": "", "diff": []},
        }
    )


def test_route_diff():
    old = _route(1, ["粗加工", "精加工"])
    new = _route(2, ["粗加工", "热处理", "精加工"])
    new.operations[0].machine.type = "CNC立加"
    log = route_diff(old, new)
    assert any(item.type == "add" for item in log.diff)
    assert any(item.type == "modify" for item in log.diff)


def test_pbom_diff_move_and_modify():
    old = _pbom(1)
    new = _pbom(2)
    new.nodes[1].parent_node_id = None
    new.nodes[1].stage = "assembly"
    log = pbom_diff(old, new)
    assert any(item.type == "move" for item in log.diff)
    assert any(item.type == "modify" for item in log.diff)
