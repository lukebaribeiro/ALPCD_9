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
