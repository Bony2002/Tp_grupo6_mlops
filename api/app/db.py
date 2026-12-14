"""Una conexión de solo lectura por consulta; cierre incluso ante errores."""

from contextlib import contextmanager
import psycopg2

from app.config import Settings


@contextmanager
def read_connection(settings: Settings):
    connection = psycopg2.connect(**settings.connection_kwargs())
    try:
        connection.set_session(readonly=True, isolation_level="REPEATABLE READ")
        with connection:
            yield connection
    finally:
        # `with connection` termina la transacción, pero no cierra la conexión.
        connection.close()
