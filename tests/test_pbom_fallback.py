from backend.agent.tools import generate_pbom_from_design_bom, normalize_design_bom


def test_pbom_fallback_uses_production_structure_and_rd_qty():
    rd_input = {
        "product": {"id": "P-1", "name": "测试产品"},
        "nodes": [
            {
                "node_id": "R1",
                "parent_node_id": None,
                "part_no": "A",
                "name": "总成A",
                "qty": 1,
                "uom": "pcs",
                "attributes": {},
            },
            {
                "node_id": "R2",
                "parent_node_id": "R1",
                "part_no": "B",
                "name": "子件B",
                "qty": 5,
                "uom": "pcs",
                "attributes": {},
            },
        ],
    }

    template = {
        "nodes": [
            {"level": 0, "part_no": "T_ROOT", "name": "模板根", "qty": 1},
            {"level": 1, "part_no": "B", "name": "模板B", "qty": 2},
            {"level": 1, "part_no": "C", "name": "模板C", "qty": 3},
        ]
    }

    design, _ = normalize_design_bom(rd_input)
    pbom = generate_pbom_from_design_bom(
        design_bom=design,
        params={"structure_template_nodes": template["nodes"]},
    )

    nodes = pbom.nodes
    assert nodes[0].part_no == "T_ROOT"
    assert nodes[1].parent_node_id == nodes[0].node_id
    assert nodes[2].parent_node_id == nodes[0].node_id

    node_b = next(n for n in nodes if n.part_no == "B")
    node_c = next(n for n in nodes if n.part_no == "C")
    assert node_b.qty == 5
    assert node_c.qty == 3
