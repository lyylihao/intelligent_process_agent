from __future__ import annotations

import json

from sqlalchemy import desc, select

from backend.agent.models import ProductionBOMModel, RouteModel
from backend.db.database import PBOMEntity, RouteEntity, SessionEntity, SessionLocal


class PlatformRepository:
    def __init__(self):
        self._session_factory = SessionLocal

    def create_session(self, session_id: str) -> SessionEntity:
        with self._session_factory() as db:
            entity = SessionEntity(session_id=session_id)
            db.add(entity)
            db.commit()
            db.refresh(entity)
            return entity

    def get_session(self, session_id: str) -> SessionEntity | None:
        with self._session_factory() as db:
            return db.get(SessionEntity, session_id)

    def ensure_session(self, session_id: str) -> None:
        if self.get_session(session_id) is None:
            self.create_session(session_id)

    def update_summary_text(self, session_id: str, summary_text: str) -> None:
        with self._session_factory() as db:
            entity = db.get(SessionEntity, session_id)
            if not entity:
                entity = SessionEntity(session_id=session_id, summary_text=summary_text)
                db.add(entity)
            else:
                entity.summary_text = summary_text
            db.commit()

    def get_summary_text(self, session_id: str) -> str:
        session = self.get_session(session_id)
        return session.summary_text if session else ""

    def save_pbom(self, session_id: str, pbom: ProductionBOMModel) -> None:
        with self._session_factory() as db:
            db.add(
                PBOMEntity(
                    session_id=session_id,
                    version=pbom.version,
                    pbom_json=json.dumps(pbom.model_dump(), ensure_ascii=False),
                )
            )
            db.commit()

    def get_latest_pbom(self, session_id: str) -> ProductionBOMModel | None:
        with self._session_factory() as db:
            stmt = (
                select(PBOMEntity)
                .where(PBOMEntity.session_id == session_id)
                .order_by(desc(PBOMEntity.version))
                .limit(1)
            )
            row = db.execute(stmt).scalar_one_or_none()
            if not row:
                return None
            return ProductionBOMModel.model_validate(json.loads(row.pbom_json))

    def get_pbom_by_version(self, session_id: str, version: int) -> ProductionBOMModel | None:
        with self._session_factory() as db:
            stmt = select(PBOMEntity).where(PBOMEntity.session_id == session_id, PBOMEntity.version == version)
            row = db.execute(stmt).scalar_one_or_none()
            if not row:
                return None
            return ProductionBOMModel.model_validate(json.loads(row.pbom_json))

    def get_pbom_versions(self, session_id: str) -> list[int]:
        with self._session_factory() as db:
            stmt = (
                select(PBOMEntity.version)
                .where(PBOMEntity.session_id == session_id)
                .order_by(PBOMEntity.version.asc())
            )
            return [r[0] for r in db.execute(stmt).all()]

    def save_route(self, session_id: str, route: RouteModel) -> None:
        with self._session_factory() as db:
            db.add(
                RouteEntity(
                    session_id=session_id,
                    version=route.version,
                    route_json=json.dumps(route.model_dump(), ensure_ascii=False),
                )
            )
            db.commit()

    def get_latest_route(self, session_id: str) -> RouteModel | None:
        with self._session_factory() as db:
            stmt = (
                select(RouteEntity)
                .where(RouteEntity.session_id == session_id)
                .order_by(desc(RouteEntity.version))
                .limit(1)
            )
            row = db.execute(stmt).scalar_one_or_none()
            if not row:
                return None
            return RouteModel.model_validate(json.loads(row.route_json))

    def get_route_by_version(self, session_id: str, version: int) -> RouteModel | None:
        with self._session_factory() as db:
            stmt = select(RouteEntity).where(RouteEntity.session_id == session_id, RouteEntity.version == version)
            row = db.execute(stmt).scalar_one_or_none()
            if not row:
                return None
            return RouteModel.model_validate(json.loads(row.route_json))

    def get_route_versions(self, session_id: str) -> list[int]:
        with self._session_factory() as db:
            stmt = (
                select(RouteEntity.version)
                .where(RouteEntity.session_id == session_id)
                .order_by(RouteEntity.version.asc())
            )
            return [r[0] for r in db.execute(stmt).all()]
