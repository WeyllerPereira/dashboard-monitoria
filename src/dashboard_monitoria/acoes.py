"""Transforma os números em ações para a monitoria e a supervisão.

Cada regra é simples de explicar numa reunião. Os limites ficam em `Regras`
para serem ajustados à realidade de cada operação.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from . import consultas as q
from .consultas import Filtro


@dataclass(frozen=True)
class Regras:
    pareto_pct: float = 50.0          # processos que somam até X% das dúvidas viram prioridade de revisão
    erro_pct: float = 25.0            # processo onde muito do que chega já é erro cometido
    erro_minimo: int = 10             # ... com pelo menos N registros, para não alarmar à toa
    peso_equipe: float = 1.8          # processo pesa X vezes mais numa equipe do que no geral
    peso_equipe_minimo: int = 8
    indice_atendente: float = 1.5     # atendente com 50% acima da média da própria equipe
    atendente_minimo: int = 8
    reincidencia_janela: int = 30
    reincidencia_minimo: int = 4


@dataclass(frozen=True)
class Acao:
    prioridade: int                   # 1 = fazer primeiro
    tipo: str
    titulo: str
    detalhe: str


def _pct(valor: float) -> str:
    return f"{valor:.0f}%"


def _data(iso: str) -> str:
    """'2025-10-31' ou '2025-10-31 14:37' -> '31/10/2025' ou '31/10/2025 14:37'."""
    dia, _, hora = iso.partition(" ")
    return "/".join(reversed(dia.split("-"))) + (f" {hora}" if hora else "")


def _dec(valor: float) -> str:
    return f"{valor:.1f}".replace(".", ",")


def gerar_acoes(conn: sqlite3.Connection, filtro: Filtro = Filtro(), regras: Regras = Regras()) -> list[Acao]:
    acoes: list[Acao] = []

    processos = q.por_processo(conn, filtro)
    total = sum(p["total"] for p in processos)
    if not total:
        return acoes

    # 1. Pareto: poucos processos concentram a maior parte das dúvidas.
    foco = []
    for p in processos:
        foco.append(p)
        if p["pct_acumulado"] >= regras.pareto_pct:
            break
    if len(foco) < len(processos):
        nomes = ", ".join(p["processo"] for p in foco)
        acoes.append(Acao(
            1, "procedimento",
            f"Revisar o material de {len(foco)} processo(s): {_pct(foco[-1]['pct_acumulado'])} das dúvidas",
            f"{nomes}. Reescrever o passo a passo e fazer uma reciclagem curta resolve a maior parte do volume.",
        ))

    # 2. Processo em que o problema já chega como erro, não como dúvida.
    for p in processos:
        if p["total"] >= regras.erro_minimo and p["pct_erro"] >= regras.erro_pct:
            acoes.append(Acao(
                1, "procedimento",
                f"{p['processo']}: {_pct(p['pct_erro'])} dos registros já são erro",
                "O atendente erra antes de perguntar. Sinal de procedimento confuso ou de mudança mal comunicada.",
            ))

    # 3. Equipe com dificuldade concentrada num processo.
    for c in q.matriz_equipe_processo(conn, filtro):
        if filtro.equipe:
            break  # com uma equipe só não existe comparação
        if c["total"] >= regras.peso_equipe_minimo and c["peso_relativo"] >= regras.peso_equipe:
            acoes.append(Acao(
                2, "equipe",
                f"Treinar a equipe {c['equipe']} em {c['processo']}",
                f"Na equipe, o processo pesa {_dec(c['peso_relativo'])}x mais que no geral ({c['total']} registros).",
            ))

    # 4. Atendente muito acima da própria equipe.
    for a in q.por_atendente(conn, filtro):
        if a["total"] >= regras.atendente_minimo and a["indice"] >= regras.indice_atendente:
            contexto = (
                "Está em ambientação: acompanhar de perto, é esperado perguntar mais."
                if a["novato"] else
                "Não é novato: vale um feedback individual para entender a causa."
            )
            acoes.append(Acao(
                2 if not a["novato"] else 3, "atendente",
                f"{a['atendente']} ({a['equipe']}): {a['total']} registros, {_dec(a['indice'])}x a média da equipe",
                contexto,
            ))

    # 5. Mesma dúvida repetida: a explicação não fixou. Uma ação só, com os casos mais fortes.
    repetidas = q.reincidencias(conn, filtro, regras.reincidencia_janela, regras.reincidencia_minimo)
    if repetidas:
        casos = "; ".join(f"{r['atendente']} em {r['processo']} ({r['vezes']}x)" for r in repetidas[:5])
        resto = f" e mais {len(repetidas) - 5}" if len(repetidas) > 5 else ""
        acoes.append(Acao(
            2, "reincidencia",
            f"{len(repetidas)} caso(s) de dúvida repetida nos últimos {regras.reincidencia_janela} dias",
            f"{casos}{resto}. Trocar a explicação por um acompanhamento num atendimento real.",
        ))

    # 6. Dúvidas sem resposta.
    abertas = q.pendentes(conn, filtro)
    if abertas:
        acoes.append(Acao(
            1, "pendencia",
            f"{len(abertas)} dúvida(s) sem resposta",
            f"A mais antiga é de {_data(abertas[0]['registrada_em'])} ({abertas[0]['atendente']}, {abertas[0]['processo']}).",
        ))

    return sorted(acoes, key=lambda a: a.prioridade)
