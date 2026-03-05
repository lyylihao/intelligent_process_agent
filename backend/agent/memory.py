from __future__ import annotations

from typing import Optional


class ConversationMemory:
    """Rolling summary memory persisted in SQLite via repository."""

    def __init__(self, repo):
        self.repo = repo

    def get_summary(self, session_id: str) -> str:
        session = self.repo.get_session(session_id)
        if not session:
            return ""
        return session.summary_text or ""

    def update_summary(self, session_id: str, user_text: str, assistant_text: str, llm=None) -> str:
        previous = self.get_summary(session_id)
        updated = self._summarize(previous, user_text, assistant_text, llm)
        self.repo.update_summary_text(session_id, updated)
        return updated

    def _summarize(self, previous: str, user_text: str, assistant_text: str, llm=None) -> str:
        if llm is not None:
            try:
                from langchain_core.prompts import ChatPromptTemplate

                prompt = ChatPromptTemplate.from_messages(
                    [
                        (
                            "system",
                            "你是工艺路线会话摘要器。保留关键约束、偏好、未决问题，输出不超过300字中文摘要。",
                        ),
                        (
                            "human",
                            "已有摘要：{previous}\n\n用户输入：{user}\n\n系统响应：{assistant}\n\n请输出新摘要。",
                        ),
                    ]
                )
                chain = prompt | llm
                summary = chain.invoke(
                    {"previous": previous, "user": user_text, "assistant": assistant_text}
                ).content
                return (summary or "").strip()[:1200]
            except Exception:
                pass

        merged = (
            f"{previous}\n"
            f"用户: {user_text[:160]}\n"
            f"系统: {assistant_text[:220]}"
        ).strip()
        if len(merged) <= 1200:
            return merged
        return merged[-1200:]
