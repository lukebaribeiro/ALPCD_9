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

def para_numero(texto):
    """Transforma o texto de uma célula (ex.: "1,005") num número."""
    limpo = re.sub(r"[^\d.]", "", texto)   # fica só com dígitos e ponto
    if limpo == "":
        return None
    return float(limpo)


def extrair_tabelas(soup):
    """Devolve as tabelas por peso corporal: a 1.ª é a masculina, a 2.ª a feminina."""
    tabelas = []
    for tabela in soup.find_all("table"):
        linhas = tabela.find_all("tr")
        # as tabelas que interessam começam pela coluna "BW" (bodyweight)
        if not linhas or not linhas[0].text.strip().startswith("BW"):
            continue
        valores = []
        for linha in linhas[1:]:
            celulas = linha.find_all(["th", "td"])
            if len(celulas) != 6:
                continue
            valores.append({"bodyweight_lb": para_numero(celulas[0].text),
                            "Beginner": para_numero(celulas[1].text),
                            "Novice": para_numero(celulas[2].text),
                            "Intermediate": para_numero(celulas[3].text),
                            "Advanced": para_numero(celulas[4].text),
                            "Elite": para_numero(celulas[5].text)})
        tabelas.append(valores)
    return tabelas


def extrair_relacionados(soup, slug):
    """Lê os slugs da secção "More Exercises" da página."""
    relacionados = []
    titulo = soup.find(["h2", "h3"], string=re.compile("More Exercises"))
    if titulo is None:
        return relacionados
    for a in titulo.find_all_next("a", href=True):
        # só links do tipo .../strength-standards/<slug>
        m = re.search(r"/strength-standards/([a-z0-9-]+)$", a["href"])
        if m and m.group(1) != slug and m.group(1) not in relacionados:
            relacionados.append(m.group(1))
    return relacionados


def scrape_exercise(slug):
    """Alínea b): devolve os dados de força de um exercício dado o slug."""
    # o /lb garante que os valores vêm em libras
    soup = criar_soup(obter_html(f"{URL}/{slug}/lb"))

    # tirar o sufixo, ex.: "Bench Press Standards (lb)" -> "Bench Press"
    titulo = soup.find("h1").text.strip()
    nome = re.sub(r"\s*(Strength )?Standards.*$", "", titulo)

    tabelas = extrair_tabelas(soup)
    if len(tabelas) < 2:
        raise ValueError(f"Não encontrei as tabelas de '{slug}'.")

    return {"name": nome,
            "slug": slug,
            "standards_male": tabelas[0],
            "standards_female": tabelas[1],
            "records": {},   # a página não mostra recordes mundiais
            "related": extrair_relacionados(soup, slug)}
