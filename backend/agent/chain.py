from __future__ import annotations

import json
import os
from typing import Any

from backend.agent.diff import pbom_diff, route_diff
from backend.agent.fallback import (
    generate_pbom_fallback,
    generate_route_fallback,
    revise_pbom_fallback,
    revise_route_fallback,
)
from backend.agent.models import DesignBOMInput, ProductSpec, ProductionBOMModel, RouteModel
from backend.agent.tools import normalize_design_bom, normalize_spec, spec_from_pbom


class PlatformAgent:
    def __init__(self) -> None:
        self.model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.base_url = os.getenv("OPENAI_BASE_URL")
        self.api_key = os.getenv("OPENAI_API_KEY")
        self._llm = None
        self._route_parser = None
        self._pbom_parser = None
        self._setup_langchain()

    @property
    def llm_enabled(self) -> bool:
        return self._llm is not None and self._route_parser is not None and self._pbom_parser is not None

    def _setup_langchain(self) -> None:
        if not self.api_key:
            return
        try:
            from langchain_core.output_parsers import PydanticOutputParser
            from langchain_openai import ChatOpenAI

            self._llm = ChatOpenAI(
                model=self.model_name,
                api_key=self.api_key,
                base_url=self.base_url,
                temperature=0,
            )
            self._route_parser = PydanticOutputParser(pydantic_object=RouteModel)
            self._pbom_parser = PydanticOutputParser(pydantic_object=ProductionBOMModel)
        except Exception:
            self._llm = None
            self._route_parser = None
            self._pbom_parser = None

    def generate_pbom_v1(
        self,
        design_bom_json: dict[str, Any] | list[dict[str, Any]],
        product_index: int = 0,
        line: str | None = None,
        site: str | None = None,
        constraints: dict[str, Any] | None = None,
    ) -> tuple[ProductionBOMModel, DesignBOMInput, list[str], bool]:
        design_bom, assumptions = normalize_design_bom(design_bom_json, product_index)
        params = {"line": line, "site": site, "constraints": constraints or {}}
        pbom = generate_pbom_fallback(design_bom, version=1, params=params)

        used_llm = False
        if self.llm_enabled:
            llm_pbom = self._generate_pbom_with_llm(design_bom, params=params, version=1)
            if llm_pbom is not None:
                pbom = llm_pbom
                used_llm = True

        pbom.assumptions = assumptions + pbom.assumptions
        pbom.change_log = pbom_diff(None, pbom)
        return pbom, design_bom, assumptions, used_llm

    def revise_pbom(
        self,
        current_pbom: ProductionBOMModel,
        instruction: str,
        conversation_summary: str,
        locked_nodes: list[str] | None = None,
    ) -> tuple[ProductionBOMModel, bool]:
        revised = None
        used_llm = False

        if self.llm_enabled:
            revised = self._revise_pbom_with_llm(
                current_pbom=current_pbom,
                instruction=instruction,
                conversation_summary=conversation_summary,
                locked_nodes=locked_nodes or [],
            )
            if revised is not None:
                used_llm = True

        if revised is None:
            revised = revise_pbom_fallback(
                pbom=current_pbom,
                instruction=instruction,
                conversation_summary=conversation_summary,
                locked_nodes=locked_nodes,
            )

        revised.version = current_pbom.version + 1
        revised.pbom_id = current_pbom.pbom_id
        revised.product_id = current_pbom.product_id
        revised.change_log = pbom_diff(current_pbom, revised)
        return revised, used_llm

    def generate_route_v1(
        self,
        spec_json: dict[str, Any] | list[dict[str, Any]] | None,
        pbom_json: dict[str, Any] | None,
        product_index: int = 0,
        missing_strategy: str = "mark",
    ) -> tuple[RouteModel, ProductSpec, list[str], bool]:
        assumptions: list[str] = []

        if pbom_json is not None:
            pbom = ProductionBOMModel.model_validate(pbom_json)
            spec, pbom_assumptions = spec_from_pbom(pbom)
            assumptions.extend(pbom_assumptions)
        elif spec_json is not None:
            spec, spec_assumptions = normalize_spec(spec_json, product_index)
            assumptions.extend(spec_assumptions)
        else:
            raise ValueError("spec_json 和 pbom_json 不能同时为空")

        route = generate_route_fallback(spec=spec, version=1)
        used_llm = False

        if self.llm_enabled:
            llm_route = self._generate_route_with_llm(spec=spec, version=1, missing_strategy=missing_strategy)
            if llm_route is not None:
                route = llm_route
                used_llm = True

        route.assumptions = assumptions + route.assumptions
        route.change_log = route_diff(None, route)
        return route, spec, assumptions, used_llm

    def revise_route(
        self,
        current_route: RouteModel,
        instruction: str,
        conversation_summary: str,
        spec: ProductSpec,
        locked_ops: list[str] | None = None,
    ) -> tuple[RouteModel, bool]:
        revised = None
        used_llm = False

        if self.llm_enabled:
            revised = self._revise_route_with_llm(
                current_route=current_route,
                instruction=instruction,
                conversation_summary=conversation_summary,
                spec=spec,
                locked_ops=locked_ops or [],
            )
            if revised is not None:
                used_llm = True

        if revised is None:
            revised = revise_route_fallback(
                route=current_route,
                instruction=instruction,
                conversation_summary=conversation_summary,
                spec=spec,
                locked_ops=locked_ops,
            )

        revised.version = current_route.version + 1
        revised.route_id = current_route.route_id
        revised.product_id = current_route.product_id
        revised.change_log = route_diff(current_route, revised)
        return revised, used_llm

    def _generate_pbom_with_llm(self, design_bom: DesignBOMInput, params: dict[str, Any], version: int) -> ProductionBOMModel | None:
        from langchain_core.prompts import ChatPromptTemplate

        assert self._pbom_parser is not None
        format_instructions = self._pbom_parser.get_format_instructions()
        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "你是生产BOM转换助手。输出严格JSON，不要markdown。\n{format_instructions}",
                ),
                (
                    "human",
                    "输入设计BOM:\n{bom_json}\n\n参数:\n{params_json}\n\n"
                    "请生成 PBOM v{version}，节点需包含 stage/make_buy/validation/change_log。",
                ),
            ]
        )

        chain = prompt | self._llm
        payload = {
            "format_instructions": format_instructions,
            "bom_json": json.dumps(design_bom.model_dump(), ensure_ascii=False, indent=2),
            "params_json": json.dumps(params, ensure_ascii=False, indent=2),
            "version": version,
        }
        for _ in range(2):
            try:
                text = chain.invoke(payload).content
                return self._pbom_parser.parse(text)
            except Exception:
                payload["bom_json"] += "\n请仅返回合法JSON。"
        return None

    def _revise_pbom_with_llm(
        self,
        current_pbom: ProductionBOMModel,
        instruction: str,
        conversation_summary: str,
        locked_nodes: list[str],
    ) -> ProductionBOMModel | None:
        from langchain_core.prompts import ChatPromptTemplate

        assert self._pbom_parser is not None
        format_instructions = self._pbom_parser.get_format_instructions()
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", "你是PBOM修订助手。仅输出合法JSON。\n{format_instructions}"),
                (
                    "human",
                    "当前PBOM:\n{pbom_json}\n\n历史摘要:{summary}\n\n用户指令:{instruction}\n\n"
                    "锁定节点:{locked_nodes}\n\n输出更新后的PBOM。",
                ),
            ]
        )

        chain = prompt | self._llm
        payload = {
            "format_instructions": format_instructions,
            "pbom_json": json.dumps(current_pbom.model_dump(), ensure_ascii=False, indent=2),
            "summary": conversation_summary,
            "instruction": instruction,
            "locked_nodes": json.dumps(locked_nodes, ensure_ascii=False),
        }
        for _ in range(2):
            try:
                text = chain.invoke(payload).content
                parsed = self._pbom_parser.parse(text)
                current_ids = {n.node_id for n in current_pbom.nodes}
                for nid in locked_nodes:
                    if nid in current_ids and nid not in {n.node_id for n in parsed.nodes}:
                        return None
                return parsed
            except Exception:
                payload["instruction"] += "\n请仅返回合法JSON。"
        return None

    def _generate_route_with_llm(self, spec: ProductSpec, version: int, missing_strategy: str) -> RouteModel | None:
        from langchain_core.prompts import ChatPromptTemplate

        assert self._route_parser is not None
        format_instructions = self._route_parser.get_format_instructions()
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", "你是工艺路线生成助手。仅输出合法JSON。\n{format_instructions}"),
                (
                    "human",
                    "输入规格:\n{spec_json}\n\n缺失策略:{missing_strategy}\n\n请生成 Route v{version}。",
                ),
            ]
        )

        chain = prompt | self._llm
        payload = {
            "format_instructions": format_instructions,
            "spec_json": json.dumps(spec.model_dump(), ensure_ascii=False, indent=2),
            "missing_strategy": missing_strategy,
            "version": version,
        }
        for _ in range(2):
            try:
                text = chain.invoke(payload).content
                return self._route_parser.parse(text)
            except Exception:
                payload["spec_json"] += "\n请仅返回合法JSON。"
        return None

    def _revise_route_with_llm(
        self,
        current_route: RouteModel,
        instruction: str,
        conversation_summary: str,
        spec: ProductSpec,
        locked_ops: list[str],
    ) -> RouteModel | None:
        from langchain_core.prompts import ChatPromptTemplate

        assert self._route_parser is not None
        format_instructions = self._route_parser.get_format_instructions()
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", "你是工艺路线修订助手。仅输出合法JSON。\n{format_instructions}"),
                (
                    "human",
                    "当前路线:\n{route_json}\n\n规格:\n{spec_json}\n\n历史摘要:{summary}\n\n"
                    "指令:{instruction}\n\n锁定工序:{locked_ops}\n\n输出新路线。",
                ),
            ]
        )

        chain = prompt | self._llm
        payload = {
            "format_instructions": format_instructions,
            "route_json": json.dumps(current_route.model_dump(), ensure_ascii=False, indent=2),
            "spec_json": json.dumps(spec.model_dump(), ensure_ascii=False, indent=2),
            "summary": conversation_summary,
            "instruction": instruction,
            "locked_ops": json.dumps(locked_ops, ensure_ascii=False),
        }
        for _ in range(2):
            try:
                text = chain.invoke(payload).content
                parsed = self._route_parser.parse(text)
                current_ids = {o.op_id for o in current_route.operations}
                for oid in locked_ops:
                    if oid in current_ids and oid not in {o.op_id for o in parsed.operations}:
                        return None
                return parsed
            except Exception:
                payload["instruction"] += "\n请仅返回合法JSON。"
        return None
