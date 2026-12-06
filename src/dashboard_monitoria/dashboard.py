"""Gera o dashboard: um único arquivo HTML, sem servidor e sem biblioteca externa.

Os registros vão embutidos em JSON compacto; os filtros (período, equipe, processo)
e os gráficos são calculados no navegador. As ações sugeridas vêm do Python,
calculadas sobre o período completo.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from pathlib import Path

from . import consultas as q
from .acoes import Regras, gerar_acoes
from .consultas import Filtro

MODELO = Path(__file__).parent / "modelo.html"
MARCADOR = "__DADOS__"


def montar_dados(conn: sqlite3.Connection, regras: Regras = Regras(), dias_novato: int = 90) -> dict:
    equipes = [r["nome"] for r in conn.execute("SELECT nome FROM equipes ORDER BY nome")]
    idx_equipe = {nome: i for i, nome in enumerate(equipes)}

    inicio, fim = q.periodo(conn)
    referencia = date.fromisoformat(inicio) if inicio else date.today()

    atendentes, idx_atendente = [], {}
    for r in conn.execute(
        "SELECT a.id, a.nome, e.nome AS equipe, a.admissao FROM atendentes a "
        "JOIN equipes e ON e.id = a.equipe_id ORDER BY a.nome"
    ):
        idx_atendente[r["id"]] = len(atendentes)
        novato = bool(r["admissao"]) and (referencia - date.fromisoformat(r["admissao"])).days < dias_novato
        atendentes.append({"n": r["nome"], "e": idx_equipe[r["equipe"]], "nov": novato})

    processos, idx_processo = [], {}
    for r in conn.execute("SELECT id, nome, area FROM processos ORDER BY nome"):
        idx_processo[r["id"]] = len(processos)
        processos.append({"n": r["nome"], "a": r["area"]})

    registros = [
        [r["dia"], idx_atendente[r["atendente_id"]], idx_processo[r["processo_id"]],
         1 if r["tipo"] == "erro" else 0, r["minutos_resposta"]]
        for r in conn.execute(
            "SELECT dia, atendente_id, processo_id, tipo, minutos_resposta FROM v_duvidas ORDER BY registrada_em"
        )
    ]

    return {
        "gerado_em": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "inicio": inicio,
        "fim": fim,
        "equipes": equipes,
        "atendentes": atendentes,
        "processos": processos,
        "registros": registros,
        "regras": {
            "reincidencia_janela": regras.reincidencia_janela,
            "reincidencia_minimo": regras.reincidencia_minimo,
            "indice_atendente": regras.indice_atendente,
        },
        "acoes": [a.__dict__ for a in gerar_acoes(conn, Filtro(), regras)],
    }


def renderizar(dados: dict) -> str:
    # "</" dentro do JSON fecharia a tag <script> antes da hora
    texto = json.dumps(dados, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return MODELO.read_text(encoding="utf-8").replace(MARCADOR, texto, 1)


def gerar_dashboard(conn: sqlite3.Connection, saida: str | Path, regras: Regras = Regras()) -> Path:
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(renderizar(montar_dados(conn, regras)), encoding="utf-8")
    return saida
