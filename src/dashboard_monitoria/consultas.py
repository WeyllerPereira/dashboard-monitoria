"""Consultas SQL que respondem às perguntas da monitoria.

- Quais processos geram mais dúvida? (onde revisar o procedimento ou treinar)
- Qual equipe tem dificuldade num processo específico? (treinamento por equipe)
- Quem pergunta muito acima da própria equipe? (feedback individual)
- Quem volta a perguntar a mesma coisa? (reincidência: a explicação não fixou)
"""

from __future__ import annotations

import sqlite3
import statistics
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Filtro:
    inicio: str | None = None   # 'AAAA-MM-DD', inclusive
    fim: str | None = None      # 'AAAA-MM-DD', inclusive
    equipe: str | None = None

    def where(self, prefixo: str = "WHERE") -> tuple[str, list]:
        condicoes, params = [], []
        if self.inicio:
            condicoes.append("dia >= ?")
            params.append(self.inicio)
        if self.fim:
            condicoes.append("dia <= ?")
            params.append(self.fim)
        if self.equipe:
            condicoes.append("equipe = ?")
            params.append(self.equipe)
        if not condicoes:
            return "", []
        return f"{prefixo} " + " AND ".join(condicoes), params


def _linhas(conn: sqlite3.Connection, sql: str, params: list | tuple = ()) -> list[dict]:
    return [dict(linha) for linha in conn.execute(sql, params)]


def periodo(conn: sqlite3.Connection, filtro: Filtro = Filtro()) -> tuple[str | None, str | None]:
    """Primeiro e último dia efetivos do filtro (o que o filtro deixa aberto vem dos dados)."""
    where, params = filtro.where()
    linha = conn.execute(f"SELECT MIN(dia), MAX(dia) FROM v_duvidas {where}", params).fetchone()
    return filtro.inicio or linha[0], filtro.fim or linha[1]


def resumo(conn: sqlite3.Connection, filtro: Filtro = Filtro()) -> dict:
    where, params = filtro.where()
    r = _linhas(
        conn,
        f"""SELECT COUNT(*)                              AS total,
                   COALESCE(SUM(tipo = 'duvida'), 0)     AS duvidas,
                   COALESCE(SUM(tipo = 'erro'), 0)       AS erros,
                   COALESCE(SUM(minutos_resposta IS NULL), 0) AS pendentes,
                   ROUND(AVG(minutos_resposta), 1)       AS tempo_medio,
                   COUNT(DISTINCT atendente_id)          AS atendentes,
                   COUNT(DISTINCT dia)                   AS dias
            FROM v_duvidas {where}""",
        params,
    )[0]
    tempos = [
        linha[0]
        for linha in conn.execute(
            f"SELECT minutos_resposta FROM v_duvidas {where} "
            f"{'AND' if where else 'WHERE'} minutos_resposta IS NOT NULL",
            params,
        )
    ]
    r["tempo_mediano"] = statistics.median(tempos) if tempos else None
    r["pct_erro"] = round(100 * r["erros"] / r["total"], 1) if r["total"] else 0.0
    r["por_atendente_dia"] = (
        round(r["total"] / (r["atendentes"] * r["dias"]), 2) if r["atendentes"] and r["dias"] else 0.0
    )
    return r


def por_processo(conn: sqlite3.Connection, filtro: Filtro = Filtro()) -> list[dict]:
    """Volume por processo, com participação e participação acumulada (curva de Pareto)."""
    where, params = filtro.where()
    linhas = _linhas(
        conn,
        f"""SELECT processo, area,
                   COUNT(*)                     AS total,
                   SUM(tipo = 'erro')           AS erros,
                   COUNT(DISTINCT atendente_id) AS atendentes,
                   ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct
            FROM v_duvidas {where}
            GROUP BY processo_id
            ORDER BY total DESC, processo""",
        params,
    )
    total = sum(linha["total"] for linha in linhas)
    acumulado = 0
    for linha in linhas:
        acumulado += linha["total"]   # acumula a contagem, não o % arredondado (senão fecha em 100,1%)
        linha["pct_acumulado"] = round(100 * acumulado / total, 1)
        linha["pct_erro"] = round(100 * linha["erros"] / linha["total"], 1)
    return linhas


def por_equipe(conn: sqlite3.Connection, filtro: Filtro = Filtro()) -> list[dict]:
    where, params = filtro.where()
    return _linhas(
        conn,
        f"""WITH reg AS (
                SELECT equipe_id, COUNT(*) AS total, SUM(tipo = 'erro') AS erros
                FROM v_duvidas {where} GROUP BY equipe_id
            ),
            tamanho AS (SELECT equipe_id, COUNT(*) AS atendentes FROM atendentes GROUP BY equipe_id)
            SELECT e.nome AS equipe, e.supervisor,
                   t.atendentes,
                   COALESCE(r.total, 0) AS total,
                   COALESCE(r.erros, 0) AS erros,
                   ROUND(1.0 * COALESCE(r.total, 0) / t.atendentes, 1) AS por_atendente
            FROM equipes e
            JOIN tamanho t ON t.equipe_id = e.id
            LEFT JOIN reg r ON r.equipe_id = e.id
            {"WHERE e.nome = ?" if filtro.equipe else ""}
            ORDER BY por_atendente DESC""",
        params + ([filtro.equipe] if filtro.equipe else []),
    )


def por_atendente(conn: sqlite3.Connection, filtro: Filtro = Filtro(), dias_novato: int = 90) -> list[dict]:
    """Cada atendente contra a média da própria equipe.

    `indice` = registros do atendente / média de registros por atendente da equipe.
    Quem não registrou nada entra com zero, senão a média da equipe fica inflada.
    """
    where, params = filtro.where()
    linhas = _linhas(
        conn,
        f"""WITH reg AS (
                SELECT atendente_id, COUNT(*) AS total, SUM(tipo = 'erro') AS erros
                FROM v_duvidas {where} GROUP BY atendente_id
            ),
            base AS (
                SELECT a.nome AS atendente, e.nome AS equipe, a.admissao,
                       COALESCE(r.total, 0) AS total, COALESCE(r.erros, 0) AS erros
                FROM atendentes a
                JOIN equipes e ON e.id = a.equipe_id
                LEFT JOIN reg r ON r.atendente_id = a.id
                {"WHERE e.nome = ?" if filtro.equipe else ""}
            )
            SELECT *,
                   ROUND(AVG(total) OVER (PARTITION BY equipe), 1) AS media_equipe,
                   ROUND(total / NULLIF(AVG(total) OVER (PARTITION BY equipe), 0), 2) AS indice
            FROM base
            ORDER BY indice DESC, total DESC, atendente""",
        params + ([filtro.equipe] if filtro.equipe else []),
    )
    inicio, _ = periodo(conn, filtro)
    referencia = date.fromisoformat(inicio) if inicio else date.today()
    for linha in linhas:
        linha["indice"] = linha["indice"] or 0.0
        adm = linha["admissao"]
        linha["novato"] = bool(adm) and (referencia - date.fromisoformat(adm)).days < dias_novato
    return linhas


def matriz_equipe_processo(conn: sqlite3.Connection, filtro: Filtro = Filtro()) -> list[dict]:
    """Volume de cada processo em cada equipe e o quanto ele pesa ali comparado ao todo.

    `peso_relativo` = participação do processo na equipe / participação do processo no geral.
    2,0 quer dizer que, naquela equipe, o processo aparece o dobro do normal.
    """
    where, params = filtro.where()
    return _linhas(
        conn,
        f"""WITH c AS (
                SELECT equipe, processo, COUNT(*) AS total
                FROM v_duvidas {where} GROUP BY equipe_id, processo_id
            )
            SELECT equipe, processo, total,
                   ROUND(1.0 * total / SUM(total) OVER (PARTITION BY equipe), 4) AS part_equipe,
                   ROUND(
                     (1.0 * total / SUM(total) OVER (PARTITION BY equipe)) /
                     (1.0 * SUM(total) OVER (PARTITION BY processo) / SUM(total) OVER ()), 2
                   ) AS peso_relativo
            FROM c
            ORDER BY equipe, total DESC""",
        params,
    )


def semanal(conn: sqlite3.Connection, filtro: Filtro = Filtro()) -> list[dict]:
    where, params = filtro.where()
    return _linhas(
        conn,
        f"""SELECT semana, COUNT(*) AS total, SUM(tipo = 'erro') AS erros,
                   COUNT(DISTINCT atendente_id) AS atendentes
            FROM v_duvidas {where}
            GROUP BY semana ORDER BY semana""",
        params,
    )


def reincidencias(
    conn: sqlite3.Connection, filtro: Filtro = Filtro(), janela_dias: int = 30, minimo: int = 3
) -> list[dict]:
    """Atendente que perguntou o mesmo processo `minimo` vezes ou mais nos últimos `janela_dias` do período."""
    _, fim = periodo(conn, filtro)
    if fim is None:
        return []
    inicio_janela = (date.fromisoformat(fim) - timedelta(days=janela_dias - 1)).isoformat()
    if filtro.inicio and filtro.inicio > inicio_janela:
        inicio_janela = filtro.inicio
    params: list = [inicio_janela, fim]
    extra = ""
    if filtro.equipe:
        extra = "AND equipe = ?"
        params.append(filtro.equipe)
    params.append(minimo)
    return _linhas(
        conn,
        f"""SELECT atendente, equipe, processo,
                   COUNT(*) AS vezes, SUM(tipo = 'erro') AS erros,
                   MIN(dia) AS primeira, MAX(dia) AS ultima
            FROM v_duvidas
            WHERE dia BETWEEN ? AND ? {extra}
            GROUP BY atendente_id, processo_id
            HAVING COUNT(*) >= ?
            ORDER BY vezes DESC, erros DESC, atendente""",
        params,
    )


def pendentes(conn: sqlite3.Connection, filtro: Filtro = Filtro()) -> list[dict]:
    where, params = filtro.where()
    return _linhas(
        conn,
        f"""SELECT registrada_em, atendente, equipe, processo, tipo
            FROM v_duvidas {where} {'AND' if where else 'WHERE'} minutos_resposta IS NULL
            ORDER BY registrada_em""",
        params,
    )
