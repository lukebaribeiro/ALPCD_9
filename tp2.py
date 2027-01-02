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
