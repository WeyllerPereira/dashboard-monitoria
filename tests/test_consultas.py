import pytest

from dashboard_monitoria import consultas as q
from dashboard_monitoria.consultas import Filtro


def test_resumo(conn_pequeno):
    r = q.resumo(conn_pequeno)
    assert (r["total"], r["duvidas"], r["erros"], r["pendentes"]) == (10, 8, 2, 1)
    assert r["tempo_mediano"] == 5
    assert r["pct_erro"] == 20.0


def test_resumo_vazio(conn):
    r = q.resumo(conn)
    assert r["total"] == 0 and r["tempo_mediano"] is None and r["pct_erro"] == 0.0


def test_por_processo_com_pareto(conn_pequeno):
    linhas = q.por_processo(conn_pequeno)
    assert [(p["processo"], p["total"]) for p in linhas] == [("Estorno", 4), ("Prazo", 4), ("Cadastro", 2)]
    assert [p["pct_acumulado"] for p in linhas] == [40.0, 80.0, 100.0]
    assert linhas[0]["pct_erro"] == 25.0 and linhas[2]["pct_erro"] == 50.0


def test_atendente_comparado_com_a_propria_equipe(conn_pequeno):
    linhas = {a["atendente"]: a for a in q.por_atendente(conn_pequeno)}
    assert linhas["Ana"]["media_equipe"] == 4 and linhas["Ana"]["indice"] == 1.5
    assert linhas["Beto"]["indice"] == 0.5
    # Duda não registrou nada, mas conta na média da equipe B
    assert linhas["Duda"]["total"] == 0 and linhas["Caio"]["indice"] == 2.0
    assert linhas["Beto"]["novato"] is True and linhas["Ana"]["novato"] is False


def test_peso_do_processo_na_equipe(conn_pequeno):
    m = {(c["equipe"], c["processo"]): c for c in q.matriz_equipe_processo(conn_pequeno)}
    assert m[("A", "Estorno")]["peso_relativo"] == pytest.approx(1.25)
    assert m[("B", "Prazo")]["peso_relativo"] == pytest.approx(2.5)


def test_semana_comeca_na_segunda(conn_pequeno):
    # domingo 09/03 cai na semana de 03/03; segunda 10/03 abre a semana seguinte
    assert [(s["semana"], s["total"]) for s in q.semanal(conn_pequeno)] == [("2025-03-03", 9), ("2025-03-10", 1)]


def test_reincidencia(conn_pequeno):
    tres = q.reincidencias(conn_pequeno, minimo=3)
    assert [(r["atendente"], r["processo"], r["vezes"]) for r in tres] == [("Ana", "Estorno", 3)]
    assert len(q.reincidencias(conn_pequeno, minimo=2)) == 3
    # janela de 3 dias antes do último registro (10/03) não pega as dúvidas de Ana sobre Estorno
    assert q.reincidencias(conn_pequeno, janela_dias=3, minimo=3) == []


def test_filtros(conn_pequeno):
    assert q.resumo(conn_pequeno, Filtro(equipe="B"))["total"] == 2
    assert q.resumo(conn_pequeno, Filtro(inicio="2025-03-07"))["total"] == 4
    assert q.resumo(conn_pequeno, Filtro(inicio="2025-03-04", fim="2025-03-05"))["total"] == 3
    assert [a["atendente"] for a in q.por_atendente(conn_pequeno, Filtro(equipe="B"))] == ["Caio", "Duda"]


def test_pendentes(conn_pequeno):
    abertas = q.pendentes(conn_pequeno)
    assert len(abertas) == 1 and abertas[0]["processo"] == "Prazo"
