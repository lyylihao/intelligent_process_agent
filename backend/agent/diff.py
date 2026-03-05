from __future__ import annotations

from backend.agent.models import (
    PBOMChangeLog,
    PBOMDiffItem,
    ProductionBOMModel,
    RouteChangeLog,
    RouteDiffItem,
    RouteModel,
)


def _route_signature(op: dict) -> dict:
    return {
        "sequence": op["sequence"],
        "name": op["name"],
        "purpose": op["purpose"],
        "machine": op["machine"],
        "inputs": op["inputs"],
        "outputs": op["outputs"],
        "qc": op["qc"],
        "dependencies": op["dependencies"],
        "notes": op["notes"],
    }


def route_diff(old_route: RouteModel | None, new_route: RouteModel) -> RouteChangeLog:
    if old_route is None:
        return RouteChangeLog(
            summary="初始化生成工艺路线 v1",
            diff=[RouteDiffItem(type="add", op_id=op.op_id, detail=f"新增工序: {op.name}") for op in new_route.operations],
        )

    old_ops = {op.op_id: op.model_dump() for op in old_route.operations}
    new_ops = {op.op_id: op.model_dump() for op in new_route.operations}

    diff_items: list[RouteDiffItem] = []

    for op_id, op in new_ops.items():
        if op_id not in old_ops:
            diff_items.append(RouteDiffItem(type="add", op_id=op_id, detail=f"新增工序: {op['name']}"))
            continue

        if _route_signature(old_ops[op_id]) != _route_signature(op):
            changed = [key for key in _route_signature(op) if _route_signature(old_ops[op_id])[key] != _route_signature(op)[key]]
            diff_items.append(RouteDiffItem(type="modify", op_id=op_id, detail="字段变化: " + ", ".join(changed)))

    for op_id, op in old_ops.items():
        if op_id not in new_ops:
            diff_items.append(RouteDiffItem(type="remove", op_id=op_id, detail=f"删除工序: {op['name']}"))

    if not diff_items:
        return RouteChangeLog(summary="本次修改未改变工序结构", diff=[])

    add_cnt = sum(1 for d in diff_items if d.type == "add")
    remove_cnt = sum(1 for d in diff_items if d.type == "remove")
    modify_cnt = sum(1 for d in diff_items if d.type == "modify")
    summary = f"本次共变更 {len(diff_items)} 项（新增 {add_cnt}，删除 {remove_cnt}，修改 {modify_cnt}）"
    return RouteChangeLog(summary=summary, diff=diff_items)


def _node_signature(node: dict) -> dict:
    return {
        "part_no": node["part_no"],
        "name": node["name"],
        "spec": node["spec"],
        "qty": node["qty"],
        "uom": node["uom"],
        "make_buy": node["make_buy"],
        "stage": node["stage"],
        "attributes": node["attributes"],
    }


def pbom_diff(old_pbom: ProductionBOMModel | None, new_pbom: ProductionBOMModel) -> PBOMChangeLog:
    if old_pbom is None:
        return PBOMChangeLog(
            summary="初始化生成生产BOM v1",
            diff=[PBOMDiffItem(type="add", node_id=n.node_id, detail=f"新增节点: {n.name}") for n in new_pbom.nodes],
        )

    old_nodes = {n.node_id: n.model_dump() for n in old_pbom.nodes}
    new_nodes = {n.node_id: n.model_dump() for n in new_pbom.nodes}

    diff_items: list[PBOMDiffItem] = []

    for node_id, new_node in new_nodes.items():
        if node_id not in old_nodes:
            diff_items.append(PBOMDiffItem(type="add", node_id=node_id, detail=f"新增节点: {new_node['name']}"))
            continue

        old_node = old_nodes[node_id]
        if old_node.get("parent_node_id") != new_node.get("parent_node_id"):
            diff_items.append(
                PBOMDiffItem(
                    type="move",
                    node_id=node_id,
                    detail=f"父节点由 {old_node.get('parent_node_id')} 调整为 {new_node.get('parent_node_id')}",
                )
            )

        if _node_signature(old_node) != _node_signature(new_node):
            changed = [k for k, v in _node_signature(new_node).items() if _node_signature(old_node)[k] != v]
            diff_items.append(PBOMDiffItem(type="modify", node_id=node_id, detail="字段变化: " + ", ".join(changed)))

    for node_id, old_node in old_nodes.items():
        if node_id not in new_nodes:
            diff_items.append(PBOMDiffItem(type="remove", node_id=node_id, detail=f"删除节点: {old_node['name']}"))

    if not diff_items:
        return PBOMChangeLog(summary="本次修改未改变BOM结构", diff=[])

    cnt = {"add": 0, "remove": 0, "modify": 0, "move": 0}
    for item in diff_items:
        cnt[item.type] += 1

    summary = (
        f"本次共变更 {len(diff_items)} 项（新增 {cnt['add']}，删除 {cnt['remove']}，"
        f"修改 {cnt['modify']}，移动 {cnt['move']}）"
    )
    return PBOMChangeLog(summary=summary, diff=diff_items)
