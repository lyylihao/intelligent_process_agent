# prompt.md

AI智能工艺平台（最终合并版）实现要点：
- 首页双入口：工艺生成 / BOM生成
- BOM链路：设计BOM -> 生产BOM（stage、make_buy、validation、diff、版本）
- 工艺链路：规格或PBOM -> Route（operations、资源与工时估算、diff、版本）
- 支持多轮对话修订、导出 JSON、SQLite 存储、LLM 可选、无 LLM fallback 可跑
