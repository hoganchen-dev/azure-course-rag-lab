"""The one place that opens PostgreSQL connections."""

import psycopg
from psycopg.rows import TupleRow

from core.settings import DatabaseSettings


def connect(
    settings: DatabaseSettings,
    *,
    dbname: str | None = None,
    autocommit: bool = False,
) -> psycopg.Connection[TupleRow]:
    """Open a PostgreSQL connection using keyword argments.

    Never logs, formats, or returns a conninfo string. unwraps
    "settings.postgres_password" here so secrets stay isolated to this boundary.
    """

    target_db = dbname if dbname is not None else settings.postgres_db
    return psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=target_db,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        autocommit=autocommit,
        connect_timeout=5,
        application_name="course-rag",
    )
