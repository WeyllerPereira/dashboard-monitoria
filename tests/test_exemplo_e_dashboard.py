import json
import re

from dashboard_monitoria.acoes import gerar_acoes
from dashboard_monitoria.cli import main
from dashboard_monitoria.dashboard import montar_dados, renderizar
from dashboard_monitoria.exemplo import gerar
from dashboard_monitoria.importacao import importar_linhas


def test_exemplo_e_deterministico():
    assert gerar(semanas=2, semente=7) == gerar(semanas=2, semente=7)
    assert gerar(semanas=2, semente=7) != gerar(semanas=2, semente=8)


def test_exemplo_tem_os_padroes_que_o_dashboard_precisa_mostrar(conn):
    r = importar_linhas(conn, gerar())
    assert r.inseridas > 900 and not r.rejeitadas
    tipos = {a.tipo for a in gerar_acoes(conn)}
    assert {"procedimento", "equipe", "atendente", "reincidencia"} <= tipos
    # domingo não tem operação
    assert conn.execute("SELECT COUNT(*) FROM v_duvidas WHERE strftime('%w', dia) = '0'").fetchone()[0] == 0


def test_dashboard_embute_dados_validos(conn):
    importar_linhas(conn, gerar(semanas=3))
    html = renderizar(montar_dados(conn))
    bloco = re.search(r'<script type="application/json" id="dados">(.*?)</script>', html, re.S).group(1)
    dados = json.loads(bloco)
    assert len(dados["registros"]) == conn.execute("SELECT COUNT(*) FROM duvidas").fetchone()[0]
    assert len(dados["atendentes"]) == 32 and len(dados["equipes"]) == 4
    assert "__DADOS__" not in html


def test_nome_com_tag_de_script_nao_quebra_o_html(conn):
    importar_linhas(conn, [{
        "data_hora": "2025-03-03 09:00", "atendente": "Ana</script><b>", "equipe": "A",
        "processo": "Estorno", "tipo": "duvida", "canal": "chat", "minutos_resposta": "3",
    }])
    html = renderizar(montar_dados(conn))
    assert html.count("</script>") == 2   # só as duas tags reais


def test_cli_de_ponta_a_ponta(tmp_path, capsys):
    banco, saida = tmp_path / "m.db", tmp_path / "d.html"
    assert main(["--banco", str(banco), "exemplo", "--semanas", "4"]) == 0
    assert main(["--banco", str(banco), "relatorio", "--equipe", "Mediação"]) == 0
    assert main(["--banco", str(banco), "dashboard", "--saida", str(saida)]) == 0
    texto = capsys.readouterr().out
    assert "Ações sugeridas" in texto and "equipe Mediação" in texto
    assert saida.stat().st_size > 10_000


def test_cli_recusa_dashboard_de_banco_vazio(tmp_path):
    assert main(["--banco", str(tmp_path / "vazio.db"), "dashboard", "--saida", str(tmp_path / "d.html")]) == 1
