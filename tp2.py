import json
import re
import sys
import time
import urllib.robotparser
from functools import lru_cache
from pathlib import Path

import requests
from bs4 import BeautifulSoup

import api          # TP1
import processing   # TP1


def imprimir_json(dados):
    """Imprime os dados em JSON formatado."""
    print(json.dumps(dados, indent=4, ensure_ascii=False))


URL = "https://strengthlevel.com/strength-standards"
HEADERS = {"User-Agent": "BotALPCD - Grupo 9"}

EQUIPAMENTOS = ["Barbell", "Bodyweight", "Dumbbell", "Machine", "Cable"]
NIVEIS = ["Beginner", "Novice", "Intermediate", "Advanced", "Elite"]


# Ler o robots.txt do site uma só vez (lru_cache, como no TP1)
@lru_cache
def ler_robots():
    """Lê o robots.txt do site, que diz o que os bots podem visitar."""
    robots = urllib.robotparser.RobotFileParser("https://strengthlevel.com/robots.txt")
    robots.read()
    return robots


# Obter o html (com pausa de 1 segundo entre pedidos)
def obter_html(url):
    """Faz o GET (robots.txt, pausa de 1 s, User-Agent, raise_for_status) e devolve o html."""
    if not ler_robots().can_fetch(HEADERS["User-Agent"], url):
        raise PermissionError(f"O robots.txt não permite aceder a {url}")
    time.sleep(1)
    resposta = requests.get(url, headers=HEADERS, timeout=30)
    resposta.raise_for_status()
    return resposta.text


# Objeto soup com lxml
def criar_soup(html):
    """Cria o objeto soup a partir do html."""
    return BeautifulSoup(html, "lxml")


# =====================================================================
# a) Índice de exercícios
# =====================================================================

def extrair_indice(soup):
    """Lê do soup as listas de exercícios por equipamento."""
    exercicios = []
    for titulo in soup.find_all(["h2", "h3", "h4"]):
        equipamento = titulo.text.strip()
        if equipamento in EQUIPAMENTOS:
            # a lista de exercícios vem a seguir ao título
            for a in titulo.find_next("ul").find_all("a"):
                slug = a["href"].rstrip("/").split("/")[-1]
                exercicios.append({"slug": slug,
                                   "name": a.text.strip(),
                                   "equipment": equipamento})
    return exercicios


def scrape_index():
    """Alínea a): lista de dicionários com slug, name e equipment."""
    exercicios = extrair_indice(criar_soup(obter_html(URL)))
    if not exercicios:
        raise ValueError("Índice vazio: o html do site pode ter mudado.")
    return exercicios

# =====================================================================
# b) Strength standards de um exercício
# =====================================================================

# Auxiliar: "107 lb" -> 107.0 e "< 1" -> 0.0
def limpar_numero(texto):
    """Converte o texto de uma célula em float (None se não tiver número).

    >>> limpar_numero("1,005 lb")
    1005.0
    >>> limpar_numero("< 1")
    0.0
    >>> limpar_numero("-") is None
    True
    """
    texto = texto.replace(",", "")
    if "<" in texto:
        return 0.0
    m = re.search(r"[+-]?\d+(\.\d+)?", texto)
    if m:
        return float(m.group())
    return None


# Auxiliar: tabelas por peso corporal, uma por sexo
def extrair_tabelas(soup):
    """Tabelas por peso corporal: {'male': [...], 'female': [...]}."""
    tabelas = {"male": [], "female": []}

    for tabela in soup.find_all("table"):
        trs = tabela.find_all("tr")
        if not trs:
            continue
        cabecalho = trs[0].text.strip()

        # só interessam as tabelas que começam em BW / Bodyweight
        if not re.match(r"BW|Bodyweight", cabecalho):
            continue

        # o último título antes da tabela diz o sexo
        titulo = tabela.find_previous(string=re.compile(r"\b(Male|Female)\b.*Standards"))
        if titulo is None:
            continue
        sexo = "female" if "Female" in titulo else "male"

        if tabelas[sexo]:       # já temos a deste sexo
            continue

        linhas = []
        for tr in trs[1:]:
            tds = tr.find_all("td")
            if len(tds) < 6 or "x" in tds[1].text:    # "x" = rácios, não são cargas
                continue
            linha = {"bodyweight_lb": limpar_numero(tds[0].text)}
            for i, nivel in enumerate(NIVEIS):
                linha[nivel] = limpar_numero(tds[i + 1].text)
            linhas.append(linha)
        tabelas[sexo] = linhas

    return tabelas


# Auxiliar: recordes mundiais (se existirem na página)
def extrair_recordes(texto):
    """Recordes mundiais em lb; {} se o texto não os tiver."""
    recordes = {}
    for sexo in ["male", "female"]:
        padrao = rf"\b{sexo}\b[^.]{{0,60}}?world record[^.]{{0,60}}?(\d[\d,]*)\s*lb"
        m = re.search(padrao, texto, re.IGNORECASE)
        if m:
            recordes[sexo] = int(m.group(1).replace(",", ""))
    return recordes


# Auxiliar: exercícios relacionados (secção "More Exercises" da página)
def extrair_relacionados(soup, slug):
    """Slugs da secção 'More Exercises' (sem o próprio exercício); [] se não existir."""
    relacionados = []
    titulo = soup.find("h2", string=re.compile("More Exercises"))
    if titulo is None:
        return relacionados
    caixa = titulo.find_parent("div", class_="inline-exercise-modal")
    if caixa is None:
        return relacionados
    for a in caixa.find_all("a", href=True):
        m = re.search(r"/strength-standards/([\w-]+)", a["href"])
        if m and m.group(1) != slug and m.group(1) not in relacionados:
            relacionados.append(m.group(1))
    return relacionados


# Auxiliar: exercícios como as elevações medem repetições e não lb
def extrair_unidade(soup):
    """Devolve 'reps' ou 'lb'."""
    for tabela in soup.find_all("table"):
        cabecalho = tabela.find("tr").text
        if "Strength Level" in cabecalho:
            return "reps" if "Reps" in cabecalho else "lb"
    return "lb"


def extrair_exercicio(soup, slug):
    """Constrói o dicionário do exercício a partir do soup."""
    h1 = soup.find("h1").text.strip()
    nome = re.sub(r"\s+(Strength\s+)?Standards.*", "", h1)
    tabelas = extrair_tabelas(soup)
    if not tabelas["male"] and not tabelas["female"]:
        raise ValueError(f"'{slug}' não tem tabelas de strength standards (o slug existe?)")

    return {
        "name": nome,
        "slug": slug,
        "unit": extrair_unidade(soup),
        "standards_male": tabelas["male"],
        "standards_female": tabelas["female"],
        "records": extrair_recordes(soup.get_text(" ")),
        "related": extrair_relacionados(soup, slug),
    }


def scrape_exercise(slug):
    """Alínea b): strength standards do exercício com este slug."""
    soup = criar_soup(obter_html(f"{URL}/{slug}/lb"))
    return extrair_exercicio(soup, slug)

# =====================================================================
# c) Enriquecer os exercícios da wger
# =====================================================================

# nomes da wger que são diferentes no site
IDS = {
    "barbell biceps curl": "barbell-curl",
    "biceps curls with barbell": "barbell-curl",
    "biceps curls with dumbbell": "dumbbell-curl",
    "biceps curls with sz-bar": "ez-bar-curl",
    "benchpress": "bench-press",
    "benchpress dumbbells": "dumbbell-bench-press",
    "barbell squat": "squat",
    "deadlifts": "deadlift",
    "overhead press": "shoulder-press",
    "lateral raises": "dumbbell-lateral-raise",
}


# Auxiliar: "Pull-Ups" e "pull ups" ficam iguais, e "Squats" fica "squat"
def limpar_nome(nome):
    """Nome em minúsculas, sem pontuação e sem o "s" do plural.

    O "s" só sai em palavras com 4 ou mais letras e que não acabam em "ss"
    (lookbehind), para não estragar "press".

    >>> limpar_nome("Front Squats")
    'front squat'
    >>> limpar_nome("Pull-Ups")
    'pull ups'
    >>> limpar_nome("Bench Press")
    'bench press'
    """
    nome = re.sub(r"[^a-z0-9]+", " ", nome.lower()).strip()
    return re.sub(r"(?<=[a-z]{3})(?<!s)s\b", "", nome)


def encontrar_slug(ex, index):
    """Slug do site que corresponde ao exercício da wger, ou None."""
    nome = limpar_nome(ex["name"])
    nomes = {}
    for item in index:
        nomes[limpar_nome(item["name"])] = item["slug"]

    # 1.º com o equipamento à frente (ex.: "dumbbell bench press")
    for equipamento in ex.get("equipment", []):
        chave = limpar_nome(equipamento) + " " + nome
        if chave in nomes:
            return nomes[chave]

    # 2.º nome igual, 3.º tabela de nomes diferentes
    slug = nomes.get(nome) or IDS.get(ex["name"].lower())

    # ex.: "Overhead Press" com halteres -> "dumbbell-shoulder-press"
    if "Dumbbell" in ex.get("equipment", []):
        for item in index:
            if item["slug"] == f"dumbbell-{slug}":
                return item["slug"]

    for item in index:
        if item["slug"] == slug:
            # um exercício com halteres não pode usar as cargas de outro equipamento
            if "Dumbbell" in ex.get("equipment", []) and item["equipment"] != "Dumbbell":
                return None
            return slug

    return None


def enrich_exercise(ex, index, standards_cache):
    """Alínea c): junta coverage, slug e standards ao exercício da wger."""
    resultado = dict(ex)
    slug = encontrar_slug(ex, index)

    if slug is None:
        resultado["coverage"] = False
        return resultado

    if slug not in standards_cache:       # só faz o pedido se não estiver na cache
        standards_cache[slug] = scrape_exercise(slug)

    resultado["coverage"] = True
    resultado["strengthlevel_slug"] = slug
    resultado["standards_male"] = standards_cache[slug]["standards_male"]
    resultado["standards_female"] = standards_cache[slug]["standards_female"]
    return resultado


# Atleta de referência (escolhido por nós): homem de 180 lb
SEXO = "male"
PESO = 180
# carga em lb (ou repetições) que o atleta faz em cada exercício
CARGAS = {
    "bench-press": 185, "squat": 245, "deadlift": 285, "barbell-curl": 85,
    "shoulder-press": 115, "pull-ups": 8,
    "dumbbell-curl": 35, "ez-bar-curl": 75, "dumbbell-bench-press": 65,
}


def nivel_atleta(resultado):
    """Nível que o atleta de referência atinge num exercício com cobertura."""
    carga = CARGAS.get(resultado["strengthlevel_slug"])
    tabela = resultado["standards_" + SEXO]
    if carga is None or not tabela:
        return "sem carga de referência"

    # linha com o peso corporal mais próximo
    linha = min(tabela, key=lambda x: abs(x["bodyweight_lb"] - PESO))

    nivel = "Abaixo de Beginner"
    for n in NIVEIS:
        if linha[n] is not None and carga >= linha[n]:
            nivel = n
    return nivel


# Lista simulada de exercícios, com os campos da wger
EXERCICIOS = [
    {"id": 1, "name": "Bench Press", "category": "Chest", "muscles": ["Chest"], "equipment": ["Barbell"]},
    {"id": 2, "name": "Barbell Squat", "category": "Legs", "muscles": ["Quads"], "equipment": ["Barbell"]},
    {"id": 3, "name": "Deadlifts", "category": "Back", "muscles": ["Glutes"], "equipment": ["Barbell"]},
    {"id": 4, "name": "Barbell Biceps Curl", "category": "Arms", "muscles": ["Biceps brachii"], "equipment": ["Barbell"]},
    {"id": 5, "name": "Overhead Press", "category": "Shoulders", "muscles": ["Shoulders"], "equipment": ["Barbell"]},
    {"id": 6, "name": "Pull-ups", "category": "Back", "muscles": ["Lats"], "equipment": ["Pull-up bar"]},
    {"id": 7, "name": "Cable Fly", "category": "Chest", "muscles": ["Chest"], "equipment": ["Cable"]},
]


# Pipeline com o TP1: exercícios reais da wger
def exercicios_wger(grupos, n=3):
    """Treino construído com a API wger, usando o código do TP1."""
    treino = []
    for grupo in grupos:
        for ex in api.get_exercises(api.resolve_filter(grupo), max_results=n):
            treino.append(processing.summarize(ex))
    return treino


# Cache em ficheiro, como na ficha de requests
def ler_cache(caminho="cache.json"):
    """Lê a cache; {} se ainda não existir."""
    if Path(caminho).exists():
        with open(caminho, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def guardar_cache(cache, caminho="cache.json"):
    """Guarda a cache em JSON."""
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


# =====================================================================
# MAIN
# =====================================================================
if __name__ == "__main__":
    try:
        # a)
        index = scrape_index()
        imprimir_json(index)
        print("Nº de exercícios:", len(index))

        # b)
        cache = ler_cache()
        if "bench-press" not in cache:
            cache["bench-press"] = scrape_exercise("bench-press")
        imprimir_json(cache["bench-press"])

        # c) "python tp2.py biceps chest" usa a wger; sem argumentos usa a lista simulada
        if len(sys.argv) > 1:
            treino = exercicios_wger(sys.argv[1:])
        else:
            treino = EXERCICIOS

        for ex in treino:
            r = enrich_exercise(ex, index, cache)
            # mostra o exercício enriquecido (sem as tabelas, que são grandes)
            resumo = {k: v for k, v in r.items() if not k.startswith("standards_")}
            if r["coverage"]:
                nivel = nivel_atleta(r)
                resumo["nivel_atleta"] = nivel
                if nivel == "sem carga de referência" and r["standards_" + SEXO]:
                    # sem carga definida: mostra o necessário para cada nível
                    linha = min(r["standards_" + SEXO], key=lambda x: abs(x["bodyweight_lb"] - PESO))
                    resumo["necessario_por_nivel"] = {n: linha[n] for n in NIVEIS}
            imprimir_json(resumo)

        guardar_cache(cache)

    # OSError apanha os erros de rede (requests e robots.txt) e o PermissionError
    except (OSError, api.APIError, ValueError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        sys.exit(1)
