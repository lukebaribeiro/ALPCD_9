import re

import api
import processing

TIPOS_VALIDOS = ("compound", "isolated", "any")


def parse_groups(texto):
    """Separa "biceps, back,chest" numa lista, sem repetidos.

    >>> parse_groups("biceps, back ,chest,biceps")
    ['biceps', 'back', 'chest']
    """
    grupos = []
    # separa pelas vírgulas, com ou sem espaços à volta
    for parte in re.split(r"\s*,\s*", texto.strip()):
        if parte and parte.lower() not in grupos:
            grupos.append(parte.lower())
    return grupos


def build_plan(grupos, tipo, n):
    """Para cada grupo escolhe até n exercícios do tipo pedido."""
    if tipo not in TIPOS_VALIDOS:
        raise ValueError(f"Tipo inválido: '{tipo}'. Use: {', '.join(TIPOS_VALIDOS)}")

    plano = {}
    for grupo in grupos:
        filtro = api.resolve_filter(grupo)                    # alínea b)
        escolhidos = []
        for exercicio in api.get_exercises(filtro):
            esforco = processing.classify_effort(exercicio)   # alínea c)
            if tipo == "any" or esforco == tipo:
                resumo = processing.summarize(exercicio)
                escolhidos.append({
                    "id": resumo["id"],
                    "name": resumo["name"],
                    "type": esforco,
                    "category": resumo["category"],
                    "equipment": resumo["equipment"],
                })
            if len(escolhidos) == n:                          # já temos n, passa ao grupo seguinte
                break
        plano[grupo] = escolhidos
    return plano