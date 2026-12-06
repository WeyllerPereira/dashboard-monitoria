"""Conexão com o SQLite e cadastro das dimensões (equipe, atendente, processo)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

ESQUEMA = (Path(__file__).parent / "sql" / "esquema.sql").read_text(encoding="utf-8")


def conectar(caminho: str | Path = ":memory:") -> sqlite3.Connection:
    """Abre (ou cria) o banco e garante que as tabelas existem."""
    if str(caminho) != ":memory:":
        Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(caminho))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(ESQUEMA)
    return conn


def _id(conn: sqlite3.Connection, sql: str, params: tuple) -> int | None:
    linha = conn.execute(sql, params).fetchone()
    return linha[0] if linha else None


def garantir_equipe(conn: sqlite3.Connection, nome: str, supervisor: str | None = None) -> int:
    existente = _id(conn, "SELECT id FROM equipes WHERE nome = ?", (nome,))
    if existente is not None:
        if supervisor:
            conn.execute(
                "UPDATE equipes SET supervisor = ? WHERE id = ? AND supervisor IS NULL",
                (supervisor, existente),
            )
        return existente
    return conn.execute(
        "INSERT INTO equipes (nome, supervisor) VALUES (?, ?)", (nome, supervisor or None)
    ).lastrowid


def garantir_atendente(
    conn: sqlite3.Connection, nome: str, equipe_id: int, admissao: str | None = None
) -> int:
    """Cadastra o atendente. Se ele mudou de equipe, a equipe mais recente vale."""
    existente = _id(conn, "SELECT id FROM atendentes WHERE nome = ?", (nome,))
    if existente is not None:
        conn.execute(
            "UPDATE atendentes SET equipe_id = ?, admissao = COALESCE(admissao, ?) WHERE id = ?",
            (equipe_id, admissao or None, existente),
        )
        return existente
    return conn.execute(
        "INSERT INTO atendentes (nome, equipe_id, admissao) VALUES (?, ?, ?)",
        (nome, equipe_id, admissao or None),
    ).lastrowid


def garantir_processo(conn: sqlite3.Connection, nome: str, area: str | None = None) -> int:
    existente = _id(conn, "SELECT id FROM processos WHERE nome = ?", (nome,))
    if existente is not None:
        if area:
            conn.execute(
                "UPDATE processos SET area = ? WHERE id = ? AND area = 'Sem área'", (area, existente)
            )
        return existente
    return conn.execute(
        "INSERT INTO processos (nome, area) VALUES (?, ?)", (nome, area or "Sem área")
    ).lastrowid
