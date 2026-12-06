"""Gera dados fictícios de monitoria, com padrões parecidos com os de uma operação real.

Nenhum nome, processo ou número aqui veio de empresa: tudo é sorteado com semente fixa.
Os padrões foram colocados de propósito, para o dashboard ter o que mostrar:

- poucos processos concentram a maior parte das dúvidas;
- atendente recém-contratado pergunta mais e vai caindo com as semanas;
- cada equipe tem um processo que pesa mais nela;
- alguns veteranos perguntam bem acima da equipe;
- uma mudança de regra no meio do período faz um processo disparar por duas semanas;
- parte dos atendentes repete a dúvida sobre um mesmo processo.
"""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

EQUIPES = [
    ("Reputação 1", "Carla Menezes"),
    ("Reputação 2", "Rafael Duarte"),
    ("Mediação", "Patrícia Lopes"),
    ("Pós-venda", "Marcos Tavares"),
]

# (processo, área, peso no volume, chance de já chegar como erro)
PROCESSOS = [
    ("Contestação de reclamação", "Reputação", 18, 0.14),
    ("Exclusão de avaliação negativa", "Reputação", 14, 0.22),
    ("Cálculo da reputação do vendedor", "Reputação", 12, 0.08),
    ("Mediação de devolução", "Pós-venda", 11, 0.18),
    ("Atraso de envio e prazo de postagem", "Logística", 10, 0.12),
    ("Cancelamento após faturamento", "Pós-venda", 7, 0.20),
    ("Retenção de pagamento", "Financeiro", 6, 0.34),
    ("Anúncio pausado por moderação", "Anúncios", 6, 0.10),
    ("Alteração de dados cadastrais", "Cadastro", 5, 0.06),
    ("Bloqueio por suspeita de fraude", "Segurança", 4, 0.30),
]

# processo que pesa mais em cada equipe
FOCO_EQUIPE = {
    "Reputação 2": ("Exclusão de avaliação negativa", 2.2),
    "Mediação": ("Mediação de devolução", 2.6),
    "Pós-venda": ("Cancelamento após faturamento", 3.0),
}

PRIMEIROS = [
    "Ana", "Bruno", "Camila", "Diego", "Eduarda", "Felipe", "Gabriela", "Heitor",
    "Isabela", "João", "Larissa", "Lucas", "Mariana", "Mateus", "Natália", "Otávio",
    "Paula", "Pedro", "Rafaela", "Renan", "Sabrina", "Samuel", "Tainá", "Thiago",
    "Vanessa", "Vinícius", "Yasmin", "Caio", "Letícia", "André", "Bianca", "Igor",
]
SOBRENOMES = [
    "Almeida", "Barbosa", "Cardoso", "Castro", "Costa", "Farias", "Freitas", "Gomes",
    "Lima", "Machado", "Moreira", "Nogueira", "Oliveira", "Pinheiro", "Rocha", "Sales",
]

POR_EQUIPE = 8
TAXA_BASE = 0.42          # registros por atendente por dia trabalhado
MUDANCA_REGRA = ("Retenção de pagamento", 5, 7, 3.5)   # processo, semana inicial, semana final, multiplicador


def _poisson(rnd: random.Random, media: float) -> int:
    limite, k, p = math.exp(-media), 0, 1.0
    while True:
        p *= rnd.random()
        if p <= limite:
            return k
        k += 1


def gerar(inicio: date = date(2025, 8, 4), semanas: int = 13, semente: int = 42) -> list[dict]:
    """Devolve as linhas no mesmo formato da planilha exportada (ver `importacao.py`)."""
    rnd = random.Random(semente)
    nomes = rnd.sample([f"{p} {s}" for p in PRIMEIROS for s in SOBRENOMES], len(EQUIPES) * POR_EQUIPE)

    atendentes = []
    for i, (equipe, supervisor) in enumerate(EQUIPES):
        for j in range(POR_EQUIPE):
            novato = j < 2
            dias_casa = rnd.randint(5, 40) if novato else rnd.randint(200, 1400)
            atendentes.append({
                "nome": nomes[i * POR_EQUIPE + j],
                "equipe": equipe,
                "supervisor": supervisor,
                "admissao": (inicio - timedelta(days=dias_casa)).isoformat(),
                "novato": novato,
                "fator": 1.0,
                "ponto_fraco": None,
            })
    for veterano in rnd.sample([a for a in atendentes if not a["novato"]], 3):
        veterano["fator"] = rnd.uniform(1.8, 2.2)
    for a in atendentes:
        if rnd.random() < 0.35:
            a["ponto_fraco"] = rnd.choice(PROCESSOS)[0]

    linhas = []
    fim = inicio + timedelta(weeks=semanas)
    dia = inicio
    while dia < fim:
        if dia.weekday() == 6:          # a operação abre de segunda a sábado
            dia += timedelta(days=1)
            continue
        semana = (dia - inicio).days // 7
        dias_ate_fim = (fim - dia).days
        for a in atendentes:
            if rnd.random() < 1 / 6:    # folga da escala 5x1
                continue
            taxa = TAXA_BASE * a["fator"]
            if a["novato"]:
                taxa *= 1 + 2.4 * math.exp(-semana / 4)     # curva de aprendizado
            for _ in range(_poisson(rnd, taxa)):
                pesos = []
                for nome, _area, peso, _erro in PROCESSOS:
                    if nome == a["ponto_fraco"]:
                        peso *= 4
                    foco = FOCO_EQUIPE.get(a["equipe"])
                    if foco and foco[0] == nome:
                        peso *= foco[1]
                    if nome == MUDANCA_REGRA[0] and MUDANCA_REGRA[1] <= semana <= MUDANCA_REGRA[2]:
                        peso *= MUDANCA_REGRA[3]
                    pesos.append(peso)
                processo, area, _peso, chance_erro = rnd.choices(PROCESSOS, weights=pesos)[0]
                if a["novato"]:
                    chance_erro *= 1.3
                hora = rnd.choices(range(8, 20), weights=[3, 6, 8, 8, 5, 4, 7, 8, 6, 4, 3, 2])[0]
                pico = hora in (10, 11, 14, 15)
                minutos = max(1, round(rnd.lognormvariate(1.7, 0.6) + (5 if pico else 0)))
                if dias_ate_fim <= 3 and rnd.random() < 0.12:
                    minutos = ""            # ainda sem resposta
                linhas.append({
                    "data_hora": f"{dia.isoformat()} {hora:02d}:{rnd.randint(0, 59):02d}",
                    "atendente": a["nome"],
                    "equipe": a["equipe"],
                    "supervisor": a["supervisor"],
                    "admissao": a["admissao"],
                    "processo": processo,
                    "area": area,
                    "tipo": "erro" if rnd.random() < chance_erro else "duvida",
                    "canal": rnd.choices(["chat", "chamada", "presencial"], weights=[70, 20, 10])[0],
                    "minutos_resposta": minutos,
                })
        dia += timedelta(days=1)
    return linhas
