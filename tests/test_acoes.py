from dashboard_monitoria.acoes import Regras, gerar_acoes
from dashboard_monitoria.consultas import Filtro

REGRAS = Regras(erro_minimo=2, peso_equipe_minimo=2, atendente_minimo=2, reincidencia_minimo=3)


def test_gera_cada_tipo_de_acao(conn_pequeno):
    acoes = gerar_acoes(conn_pequeno, regras=REGRAS)
    titulos = [a.titulo for a in acoes]
    assert any(t.startswith("Revisar o material de 2 processo(s): 80%") for t in titulos)
    assert "Estorno: 25% dos registros já são erro" in titulos
    assert "Cadastro: 50% dos registros já são erro" in titulos
    assert "Treinar a equipe B em Prazo" in titulos
    assert "Caio (B): 2 registros, 2,0x a média da equipe" in titulos
    assert any(t.startswith("Ana (A): 6 registros, 1,5x") for t in titulos)
    assert "1 caso(s) de dúvida repetida nos últimos 30 dias" in titulos
    assert "1 dúvida(s) sem resposta" in titulos


def test_ordenadas_por_prioridade(conn_pequeno):
    prioridades = [a.prioridade for a in gerar_acoes(conn_pequeno, regras=REGRAS)]
    assert prioridades == sorted(prioridades)


def test_limites_minimos_evitam_alarme_com_pouco_dado(conn_pequeno):
    tipos = {a.tipo for a in gerar_acoes(conn_pequeno)}   # regras padrão: amostra pequena demais
    assert "equipe" not in tipos and "atendente" not in tipos


def test_com_uma_equipe_nao_compara_equipes(conn_pequeno):
    acoes = gerar_acoes(conn_pequeno, Filtro(equipe="B"), REGRAS)
    assert not [a for a in acoes if a.tipo == "equipe"]


def test_banco_vazio_nao_gera_acao(conn):
    assert gerar_acoes(conn) == []
