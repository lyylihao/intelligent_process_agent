from backend.agent.models import ProductionBOMModel, RouteModel


def test_route_schema_validation():
    route = {
        "route_id": "R-1",
        "product_id": "P-1",
        "version": 1,
        "title": "测试路线",
        "assumptions": ["测试"],
        "operations": [
            {
                "op_id": "OP010",
                "sequence": 10,
                "name": "粗加工",
                "purpose": "去余量",
                "machine": {"type": "CNC", "model": None},
                "inputs": [],
                "outputs": [{"name": "predicted_hours", "value": 1.2, "unit": "h"}],
                "qc": {"checkpoints": ["外观"], "standards": ["图纸"]},
                "dependencies": [],
                "notes": "",
            },
            {
                "op_id": "OP020",
                "sequence": 20,
                "name": "精加工",
                "purpose": "达精度",
                "machine": {"type": "CNC", "model": None},
                "inputs": [],
                "outputs": [],
                "qc": {"checkpoints": ["尺寸"], "standards": ["IT7"]},
                "dependencies": ["OP010"],
                "notes": "",
            },
        ],
        "change_log": {"summary": "初始化", "diff": []},
    }

    parsed = RouteModel.model_validate(route)
    assert parsed.version == 1
    assert parsed.operations[1].dependencies == ["OP010"]


def test_pbom_schema_validation():
    pbom = {
        "pbom_id": "PBOM-1",
        "product_id": "P-1",
        "version": 1,
        "title": "测试PBOM",
        "assumptions": ["规则映射"],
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
                "part_no": "PKG-1",
                "name": "包装箱",
                "spec": None,
                "qty": 1,
                "uom": "pcs",
                "make_buy": "buy",
                "stage": "packaging",
                "attributes": {"material": "纸", "weight": 0.3, "remarks": None},
            },
        ],
        "validation": {"passed": True, "issues": []},
        "change_log": {"summary": "初始化", "diff": []},
    }

    parsed = ProductionBOMModel.model_validate(pbom)
    assert parsed.nodes[1].parent_node_id == "N001"
