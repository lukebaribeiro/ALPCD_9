from functools import lru_cache

import requests

BASE_URL = "https://wger.de/api/v2/"
HEADERS = {"User-Agent": "fitcli/1.0 (ALPCD 2026/27 - Universidade do Minho - Grupo 9)"}

TIMEOUT = 15      # segundos
PAGE_SIZE = 100   # registos por página
ENGLISH = 2       # id do inglês na wger


class APIError(Exception):
    """Erro ao falar com a API."""


class NotFoundError(APIError):
    """O recurso não existe (404)."""


def get_json(endpoint, params=None):
    """Faz um GET e devolve o JSON. Aceita uma rota ou um URL completo."""
    url = endpoint if endpoint.startswith("http") else BASE_URL + endpoint
    try:
        resp = requests.get(url, headers=HEADERS, params=params, timeout=TIMEOUT)
    except requests.RequestException as erro:
        raise APIError(f"Não foi possível ligar à API: {erro}") from erro

    if resp.status_code == 404:
        raise NotFoundError(f"Recurso não encontrado (404): {resp.url}")
    if resp.status_code != 200:
        raise APIError(f"A API respondeu com erro {resp.status_code}: {resp.url}")

    return resp.json()


def get_all(endpoint, params=None, max_results=None):
    """Vai buscar todas as páginas de uma rota (ou só até max_results)."""
    params = dict(params or {})
    tamanho = min(PAGE_SIZE, max_results) if max_results else PAGE_SIZE
    params.setdefault("limit", tamanho)

    resultados = []
    pagina = get_json(endpoint, params)
    while True:
        resultados.extend(pagina["results"])
        if max_results is not None and len(resultados) >= max_results:
            return resultados[:max_results]
        if not pagina["next"]:
            return resultados
        pagina = get_json(pagina["next"])  # o "next" já traz os filtros todos


def get_exercises(filtros=None, max_results=None):
    """Exercícios em inglês. Usa exerciseinfo porque já traz categoria, músculos e equipamento."""
    params = {"language": ENGLISH}
    params.update(filtros or {})
    return get_all("exerciseinfo/", params, max_results)


def get_exercise(exercise_id):
    return get_json(f"exerciseinfo/{exercise_id}/")


# lru_cache para não pedir as mesmas listas à API várias vezes no workout
@lru_cache(maxsize=None)
def get_categories():
    return get_all("exercisecategory/")


@lru_cache(maxsize=None)
def get_muscles():
    return get_all("muscle/")


def resolve_filter(termo):
    """Transforma o nome de um músculo ou categoria no filtro da API.

    Ex.: "chest" -> {"category": 11}, "biceps" -> {"muscles": 1}
    """
    alvo = termo.strip().lower()
    categorias = get_categories()
    musculos = get_muscles()

    # categorias primeiro, porque "Chest" existe nas duas listas
    for categoria in categorias:
        if categoria["name"].lower() == alvo:
            return {"category": categoria["id"]}

    # nome comum ou nome em latim do músculo
    for musculo in musculos:
        if alvo in (musculo["name_en"].lower(), musculo["name"].lower()):
            return {"muscles": musculo["id"]}

    # parte do nome, só se for um único músculo
    parecidos = [m for m in musculos if alvo in m["name"].lower()]
    if len(parecidos) == 1:
        return {"muscles": parecidos[0]["id"]}

    opcoes = sorted({c["name"] for c in categorias}
                    | {m["name_en"] or m["name"] for m in musculos})
    raise APIError(f"Músculo/categoria desconhecido: '{termo}'. "
                   f"Opções válidas: {', '.join(opcoes)}")