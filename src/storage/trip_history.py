"""Trip history store — optional approved itineraries (architecture §2.3)."""

from __future__ import annotations

import logging
from pathlib import Path

from src.config import settings
from src.models.budget import BudgetSummary
from src.models.itinerary import Itinerary
from src.models.run import TripRecord
from src.storage.db import connection, init_trips_db

logger = logging.getLogger(__name__)


class TripNotFoundError(KeyError):
    """Raised when a trip_id is not found."""


class TripHistory:
    """SQLite store for approved trip records."""

    def __init__(self, db_path: Path | None = None) -> None:
        settings.ensure_data_dirs()
        self.db_path = Path(db_path) if db_path else settings.trips_db
        init_trips_db(self.db_path)

    def save(self, record: TripRecord) -> TripRecord:
        payload = record.model_dump_json()
        with connection(self.db_path) as conn:
            conn.execute("BEGIN IMMEDIATE;")
            conn.execute(
                """
                INSERT INTO trip_records
                    (trip_id, user_id, run_id, created_at, destination, payload)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(trip_id) DO UPDATE SET
                    user_id = excluded.user_id,
                    run_id = excluded.run_id,
                    destination = excluded.destination,
                    payload = excluded.payload
                """,
                (
                    record.trip_id,
                    record.user_id,
                    record.run_id,
                    record.created_at.isoformat(),
                    record.destination,
                    payload,
                ),
            )
            conn.execute("COMMIT;")
        return record.model_copy(deep=True)

    def save_from_run(
        self,
        *,
        run_id: str,
        destination: str,
        cities: list[str],
        itinerary: Itinerary,
        budget_summary: BudgetSummary | None = None,
        user_id: str | None = None,
    ) -> TripRecord:
        record = TripRecord(
            user_id=user_id,
            run_id=run_id,
            destination=destination,
            cities=cities,
            itinerary=itinerary,
            budget_summary=budget_summary,
        )
        return self.save(record)

    def get(self, trip_id: str) -> TripRecord:
        with connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT payload FROM trip_records WHERE trip_id = ?",
                (trip_id,),
            ).fetchone()
        if row is None:
            raise TripNotFoundError(trip_id)
        return TripRecord.model_validate_json(row["payload"])

    def list_for_user(self, user_id: str) -> list[TripRecord]:
        with connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT payload FROM trip_records WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
        return [TripRecord.model_validate_json(r["payload"]) for r in rows]

    def list_for_run(self, run_id: str) -> list[TripRecord]:
        with connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT payload FROM trip_records WHERE run_id = ?",
                (run_id,),
            ).fetchall()
        return [TripRecord.model_validate_json(r["payload"]) for r in rows]
