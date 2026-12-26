"""Read committed ballots and manual deliveries for one disposable Playwright round."""

import json
import os
import re
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def snapshot(round_id):
    target = os.environ["E2E_POLL_DB"]
    if target == "compose":
        # Executed inside the CI API container, without exporting its password.
        url = make_url(os.environ["DATABASE_URL"])
        if url.host != "db" or url.database != "waytogo":
            raise ValueError("Expected the disposable Compose database")
    else:
        url = make_url(target)
        if url.host not in {"127.0.0.1", "localhost", "::1"} or not re.fullmatch(
            r"-csearch_path=wtg_browser_[0-9a-f]{32}", url.query.get("options", "")
        ):
            raise ValueError("Expected the private schema from run_live_acceptance.py")
    if url.get_backend_name() != "postgresql":
        raise ValueError("The five-user tests require PostgreSQL")

    with create_engine(url).connect() as db:
        db.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        params = {"round": round_id}
        # Keep duplicate rows and ballots with missing choices visible to the test.
        votes = db.execute(
            text("""
                SELECT b.user_id, c.option_id, b.version
                FROM ballots b LEFT JOIN ballot_choices c ON c.ballot_id = b.id
                WHERE b.round_id = :round ORDER BY b.user_id
            """),
            params,
        )
        reminders = db.execute(
            text("""
                SELECT user_id, sent_at FROM poll_reminders
                WHERE round_id = :round AND sent_at IS NOT NULL ORDER BY user_id
            """),
            params,
        )
        return {"votes": [list(row) for row in votes], "sent": [list(row) for row in reminders]}


if __name__ == "__main__":
    print(json.dumps(snapshot(sys.argv[1]), default=str))
