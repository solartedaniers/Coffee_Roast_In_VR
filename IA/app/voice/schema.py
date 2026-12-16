"""Tablas propias del asistente de voz. Se crean solo si no existen, igual que las del RAG."""
from psycopg import sql

from app.rag.database import Database
from app.voice.history import history_statements


class VoiceSchema:
    def __init__(self, database: Database):
        self.database = database

    def statements(self) -> list[sql.Composable]:
        return [
            *history_statements(),
        ]

    def ensure(self) -> None:
        with self.database.transaction() as connection:
            for statement in self.statements():
                connection.execute(statement)
