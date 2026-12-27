from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.db.session import engine
from app.models.entities import Base

_ADDITIVE_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "evidence_claim": [
        ("claim_trust_level", "VARCHAR(32) NOT NULL DEFAULT 'SOURCE_GROUNDED'"),
        ("provenance_status", "VARCHAR(32) NOT NULL DEFAULT 'SOURCE_ASSERTED'"),
        ("requires_review", "BOOLEAN NOT NULL DEFAULT 0"),
    ],
}


def init_db(target_engine: Engine | None = None) -> None:
    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    if eng.dialect.name == "sqlite":
        with eng.begin() as conn:
            for table_name, cols in _ADDITIVE_COLUMNS.items():
                existing = {
                    row[1]
                    for row in conn.execute(text(f"PRAGMA table_info({table_name});")).fetchall()
                }
                for col_name, col_ddl in cols:
                    if col_name not in existing:
                        conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_ddl};"))
