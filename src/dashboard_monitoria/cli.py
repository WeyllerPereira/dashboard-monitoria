"""Linha de comando.

    dashboard-monitoria exemplo    --banco saida/monitoria.db
    dashboard-monitoria importar   planilha.csv --banco saida/monitoria.db
    dashboard-monitoria relatorio  --banco saida/monitoria.db [--inicio --fim --equipe]
    dashboard-monitoria dashboard  --banco saida/monitoria.db --saida saida/dashboard.html
"""

from __future__ import annotations

import argparse
import sys

from . import consultas as q
from .acoes import gerar_acoes
from .banco import conectar
from .consultas import Filtro
from .dashboard import gerar_dashboard
from .exemplo import gerar
from .importacao import importar_csv, importar_linhas


def _br(valor) -> str:
    return str(valor).replace(".", ",")


def _relatorio(conn, filtro: Filtro) -> None:
    r = q.resumo(conn, filtro)
    if not r["total"]:
        print("Nenhum registro no filtro.")
        return
    inicio, fim = q.periodo(conn, filtro)
    print(f"Período {inicio} a {fim}" + (f" · equipe {filtro.equipe}" if filtro.equipe else ""))
    print(
        f"{r['total']} registros · {_br(r['pct_erro'])}% já como erro · mediana de {_br(r['tempo_mediano'])} min "
        f"até a resposta · {r['pendentes']} sem resposta · {_br(r['por_atendente_dia'])} por atendente/dia\n"
    )
    print("Processos (com % acumulado):")
    for p in q.por_processo(conn, filtro):
        print(f"  {p['total']:>5}  {_br(p['pct_acumulado']):>5}%  {p['processo']}")
    print("\nAções sugeridas:")
    for a in gerar_acoes(conn, filtro):
        print(f"  [{a.prioridade}] {a.titulo}\n      {a.detalhe}")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="dashboard-monitoria", description=__doc__.split("\n")[0])
    parser.add_argument("--banco", default="saida/monitoria.db", help="arquivo SQLite (padrão: %(default)s)")
    sub = parser.add_subparsers(dest="comando", required=True)

    ex = sub.add_parser("exemplo", help="preenche o banco com dados fictícios")
    ex.add_argument("--semente", type=int, default=42)
    ex.add_argument("--semanas", type=int, default=13)

    imp = sub.add_parser("importar", help="importa o CSV exportado da planilha da monitoria")
    imp.add_argument("csv")

    rel = sub.add_parser("relatorio", help="resumo e ações sugeridas no terminal")
    dash = sub.add_parser("dashboard", help="gera o dashboard em HTML")
    dash.add_argument("--saida", default="saida/dashboard.html")
    for p in (rel,):
        p.add_argument("--inicio")
        p.add_argument("--fim")
        p.add_argument("--equipe")

    args = parser.parse_args(argv)
    conn = conectar(args.banco)

    if args.comando == "exemplo":
        resultado = importar_linhas(conn, gerar(semanas=args.semanas, semente=args.semente))
        print(f"Exemplo gerado em {args.banco}: {resultado}")
    elif args.comando == "importar":
        resultado = importar_csv(conn, args.csv)
        print(resultado)
        for linha, motivo in resultado.rejeitadas[:20]:
            print(f"  linha {linha}: {motivo}")
        if len(resultado.rejeitadas) > 20:
            print(f"  ... e mais {len(resultado.rejeitadas) - 20}")
    elif args.comando == "relatorio":
        _relatorio(conn, Filtro(args.inicio, args.fim, args.equipe))
    elif args.comando == "dashboard":
        if not q.resumo(conn)["total"]:
            print("Banco vazio: rode 'exemplo' ou 'importar' antes.", file=sys.stderr)
            return 1
        print(f"Dashboard salvo em {gerar_dashboard(conn, args.saida)}")
    return 0
