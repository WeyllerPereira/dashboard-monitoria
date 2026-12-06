"""Importa as dúvidas exportadas da planilha da monitoria (CSV) para o banco.

A planilha original era alimentada por formulário, então chega com sujeira comum:
data em formato brasileiro, "Dúvida" com acento e maiúscula, espaço sobrando no nome,
campo de tempo vazio quando ninguém respondeu ainda. Tudo isso é normalizado aqui.
Linha que não dá para aproveitar é rejeitada com o motivo, nunca descartada em silêncio.
"""

from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable, Mapping

from .banco import garantir_atendente, garantir_equipe, garantir_processo

OBRIGATORIOS = ("data_hora", "atendente", "equipe", "processo", "tipo")

TIPOS = {
    "duvida": "duvida",
    "dúvida": "duvida",
    "erro": "erro",
    "erro de procedimento": "erro",
}

CANAIS = {
    "chat": "chat",
    "teams": "chat",
    "chamada": "chamada",
    "ligacao": "chamada",
    "ligação": "chamada",
    "presencial": "presencial",
    "": "chat",
}

FORMATOS_DATA = (
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y %H:%M:%S",
)


@dataclass
class ResultadoImportacao:
    inseridas: int = 0
    duplicadas: int = 0
    rejeitadas: list[tuple[int, str]] = field(default_factory=list)  # (linha, motivo)

    def __str__(self) -> str:
        return (
            f"{self.inseridas} inseridas, {self.duplicadas} já existiam, "
            f"{len(self.rejeitadas)} rejeitadas"
        )


def limpar_texto(valor: object) -> str:
    return " ".join(str(valor or "").split())


def converter_data(valor: str) -> str:
    texto = limpar_texto(valor)
    for formato in FORMATOS_DATA:
        try:
            return datetime.strptime(texto, formato).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            continue
    raise ValueError(f"data inválida: {texto!r}")


def converter_minutos(valor: object) -> int | None:
    texto = limpar_texto(valor).replace(",", ".")
    if not texto:
        return None
    minutos = float(texto)
    if minutos < 0:
        raise ValueError(f"tempo de resposta negativo: {texto}")
    return round(minutos)


def _normalizar(linha: Mapping[str, object]) -> dict:
    chaves = {limpar_texto(k).lower(): v for k, v in linha.items() if k is not None}
    faltando = [c for c in OBRIGATORIOS if not limpar_texto(chaves.get(c))]
    if faltando:
        raise ValueError("campo vazio: " + ", ".join(faltando))

    tipo = TIPOS.get(limpar_texto(chaves["tipo"]).lower())
    if tipo is None:
        raise ValueError(f"tipo desconhecido: {limpar_texto(chaves['tipo'])!r}")
    canal = CANAIS.get(limpar_texto(chaves.get("canal")).lower())
    if canal is None:
        raise ValueError(f"canal desconhecido: {limpar_texto(chaves.get('canal'))!r}")

    try:
        minutos = converter_minutos(chaves.get("minutos_resposta"))
    except ValueError as erro:
        raise ValueError(f"tempo de resposta inválido: {erro}") from None

    admissao = limpar_texto(chaves.get("admissao")) or None
    if admissao:
        try:
            formato = "%d/%m/%Y" if "/" in admissao else "%Y-%m-%d"
            admissao = datetime.strptime(admissao, formato).strftime("%Y-%m-%d")
        except ValueError:
            raise ValueError(f"data de admissão inválida: {admissao!r}") from None

    return {
        "registrada_em": converter_data(chaves["data_hora"]),
        "atendente": limpar_texto(chaves["atendente"]),
        "equipe": limpar_texto(chaves["equipe"]),
        "supervisor": limpar_texto(chaves.get("supervisor")) or None,
        "admissao": admissao,
        "processo": limpar_texto(chaves["processo"]),
        "area": limpar_texto(chaves.get("area")) or None,
        "tipo": tipo,
        "canal": canal,
        "minutos_resposta": minutos,
    }


def importar_linhas(
    conn: sqlite3.Connection, linhas: Iterable[Mapping[str, object]], primeira_linha: int = 2
) -> ResultadoImportacao:
    """Grava as linhas numa transação só. `primeira_linha` é o número da 1ª linha de dados no arquivo."""
    resultado = ResultadoImportacao()
    with conn:
        for numero, bruta in enumerate(linhas, start=primeira_linha):
            try:
                r = _normalizar(bruta)
            except ValueError as erro:
                resultado.rejeitadas.append((numero, str(erro)))
                continue
            equipe_id = garantir_equipe(conn, r["equipe"], r["supervisor"])
            atendente_id = garantir_atendente(conn, r["atendente"], equipe_id, r["admissao"])
            processo_id = garantir_processo(conn, r["processo"], r["area"])
            cursor = conn.execute(
                """INSERT OR IGNORE INTO duvidas
                   (registrada_em, atendente_id, processo_id, tipo, canal, minutos_resposta)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (r["registrada_em"], atendente_id, processo_id, r["tipo"], r["canal"], r["minutos_resposta"]),
            )
            if cursor.rowcount:
                resultado.inseridas += 1
            else:
                resultado.duplicadas += 1
    return resultado


def importar_csv(conn: sqlite3.Connection, caminho: str | Path) -> ResultadoImportacao:
    """Lê CSV separado por vírgula (Google Sheets) ou ponto e vírgula (Excel em português)."""
    with open(caminho, encoding="utf-8-sig", newline="") as arquivo:
        amostra = arquivo.read(4096)
        arquivo.seek(0)
        try:
            dialeto = csv.Sniffer().sniff(amostra, delimiters=",;")
        except csv.Error:
            dialeto = csv.excel
        return importar_linhas(conn, csv.DictReader(arquivo, dialect=dialeto))
