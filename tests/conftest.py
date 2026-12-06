import pytest

from dashboard_monitoria.banco import conectar
from dashboard_monitoria.importacao import importar_linhas


def linha(data_hora, atendente, equipe, processo, tipo="duvida", minutos="5", **extra):
    return {
        "data_hora": data_hora, "atendente": atendente, "equipe": equipe,
        "processo": processo, "tipo": tipo, "canal": "chat", "minutos_resposta": minutos, **extra,
    }


@pytest.fixture
def conn():
    c = conectar()
    yield c
    c.close()


@pytest.fixture
def conn_pequeno(conn):
    """Duas equipes, quatro atendentes, cenário montado à mão para conferir as contas.

    Equipe A: Ana (6 registros, 3 no mesmo processo), Beto (2). Média A = 4.
    Equipe B: Caio (2), Duda (0, não aparece nos registros). Média B = 1.
    """
    linhas = [
        linha("2025-03-03 09:00", "Ana", "A", "Estorno", admissao="2020-01-10"),
        linha("2025-03-04 09:00", "Ana", "A", "Estorno", tipo="erro"),
        linha("2025-03-05 09:00", "Ana", "A", "Estorno"),
        linha("2025-03-06 09:00", "Ana", "A", "Cadastro"),
        linha("2025-03-07 09:00", "Ana", "A", "Cadastro", tipo="erro"),
        linha("2025-03-08 09:00", "Ana", "A", "Prazo", minutos=""),
        linha("2025-03-03 10:00", "Beto", "A", "Prazo", admissao="2025-02-20"),
        linha("2025-03-10 10:00", "Beto", "A", "Estorno"),
        linha("2025-03-04 11:00", "Caio", "B", "Prazo"),
        linha("2025-03-09 11:00", "Caio", "B", "Prazo", minutos="9"),   # domingo
    ]
    importar_linhas(conn, linhas)
    from dashboard_monitoria.banco import garantir_atendente, garantir_equipe
    garantir_atendente(conn, "Duda", garantir_equipe(conn, "B"))
    conn.commit()
    return conn
