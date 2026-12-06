from dashboard_monitoria.importacao import converter_data, converter_minutos, importar_csv, importar_linhas

from conftest import linha


def test_converte_formatos_de_data_da_planilha():
    assert converter_data("2025-03-03 09:05") == "2025-03-03 09:05"
    assert converter_data("03/03/2025 09:05:59") == "2025-03-03 09:05"
    assert converter_data("  03/03/2025   09:05 ") == "2025-03-03 09:05"


def test_tempo_vazio_vira_pendente_e_aceita_virgula():
    assert converter_minutos("") is None
    assert converter_minutos("7,6") == 8


def test_normaliza_tipo_canal_e_nome(conn):
    r = importar_linhas(conn, [
        {**linha("2025-03-03 09:00", "  Ana   Lima ", "Equipe A", "Estorno", tipo="Dúvida"), "canal": "Ligação"},
        linha("2025-03-03 09:30", "ana lima", "equipe a", "estorno", tipo="Erro de procedimento"),
    ])
    assert r.inseridas == 2 and not r.rejeitadas
    assert conn.execute("SELECT COUNT(*) FROM atendentes").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM equipes").fetchone()[0] == 1
    tipos = [t for (t,) in conn.execute("SELECT tipo FROM duvidas ORDER BY registrada_em")]
    assert tipos == ["duvida", "erro"]
    assert conn.execute("SELECT canal FROM duvidas LIMIT 1").fetchone()[0] == "chamada"


def test_rejeita_com_motivo_e_numero_da_linha(conn):
    r = importar_linhas(conn, [
        linha("2025-03-03 09:00", "Ana", "A", "Estorno"),
        linha("31/02/2025 09:00", "Ana", "A", "Estorno"),
        linha("2025-03-03 10:00", "", "A", "Estorno"),
        linha("2025-03-03 11:00", "Ana", "A", "Estorno", tipo="elogio"),
        linha("2025-03-03 12:00", "Ana", "A", "Estorno", minutos="-3"),
    ])
    assert r.inseridas == 1
    motivos = dict(r.rejeitadas)
    assert "data inválida" in motivos[3]
    assert "campo vazio: atendente" in motivos[4]
    assert "tipo desconhecido" in motivos[5]
    assert "tempo de resposta" in motivos[6]


def test_reimportar_a_mesma_exportacao_nao_duplica(conn):
    dados = [linha("2025-03-03 09:00", "Ana", "A", "Estorno"), linha("2025-03-03 09:10", "Ana", "A", "Prazo")]
    importar_linhas(conn, dados)
    r = importar_linhas(conn, dados)
    assert (r.inseridas, r.duplicadas) == (0, 2)
    assert conn.execute("SELECT COUNT(*) FROM duvidas").fetchone()[0] == 2


def test_csv_com_ponto_e_virgula_e_bom(conn, tmp_path):
    arquivo = tmp_path / "planilha.csv"
    arquivo.write_text(
        "﻿data_hora;atendente;equipe;processo;tipo;canal;minutos_resposta\n"
        "03/03/2025 09:00;Ana;A;Estorno;Dúvida;Chat;4\n"
        "03/03/2025 09:20;Ana;A;Prazo;Erro;Presencial;\n",
        encoding="utf-8",
    )
    r = importar_csv(conn, arquivo)
    assert r.inseridas == 2 and not r.rejeitadas
    assert conn.execute("SELECT COUNT(*) FROM duvidas WHERE minutos_resposta IS NULL").fetchone()[0] == 1


def test_csv_com_virgula(conn, tmp_path):
    arquivo = tmp_path / "planilha.csv"
    arquivo.write_text(
        "data_hora,atendente,equipe,processo,tipo,canal,minutos_resposta\n"
        "2025-03-03 09:00,Ana,A,Estorno,duvida,chat,4\n",
        encoding="utf-8",
    )
    assert importar_csv(conn, arquivo).inseridas == 1
