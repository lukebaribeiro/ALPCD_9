import re

ENGLISH = 2


def english_translation(exercise):
    """Devolve a tradução inglesa. Se não houver, a primeira que existir.

    >>> english_translation({"translations": [{"language": 7, "name": "Supino"},
    ...                                       {"language": 2, "name": "Bench Press"}]})["name"]
    'Bench Press'
    >>> english_translation({"translations": []})
    {}
    """
    traducoes = exercise.get("translations", [])
    for traducao in traducoes:
        if traducao.get("language") == ENGLISH:
            return traducao
    return traducoes[0] if traducoes else {}


def summarize(exercise):
    """Fica só com os campos que interessam."""
    return {
        "id": exercise["id"],
        "name": english_translation(exercise).get("name", "(sem nome)"),
        "category": exercise["category"]["name"],
        "equipment": [eq["name"] for eq in exercise.get("equipment", [])],
        "muscles": [m["name_en"] or m["name"] for m in exercise.get("muscles", [])],
    }


def clean_html(texto):
    """Tira as tags HTML das descrições.

    >>> clean_html("<ol>\\n<li>Hold the bar.</li><li>Lower it.</li></ol>")
    'Hold the bar. Lower it.'
    >>> clean_html("")
    ''
    """
    if not texto:
        return ""
    texto = re.sub(r"<[^>]+>", " ", texto)   # tags -> espaço
    texto = re.sub(r"\s+", " ", texto)       # espaços seguidos -> um só
    return texto.strip()


# alínea d) equipamento

EQUIPMENT_PATTERNS = {
    # "bar" sozinho conta como barbell, menos depois de pull-up / chin-up / sz / ez
    "barbell": r"barbells?|(?<!pull-up )(?<!pullup )(?<!pull up )(?<!chin-up )"
               r"(?<!sz-)(?<!sz )(?<!ez-)(?<!ez )bars?",
    "dumbbell": r"dumbbells?",
    "cable": r"cables?",
    "machine": r"machines?",
    "bodyweight": r"body[\s-]?weight",
    "bench": r"bench(?:es)?",
    "kettlebell": r"kettlebells?",
    "resistance band": r"(?:resistance )?bands?",
    "pull-up bar": r"(?:pull|chin)[\s-]?up bars?",
    "ez-bar": r"(?:ez|sz)[\s-]bars?",
}

# compila cada regex uma vez, com \b à volta e sem distinguir maiúsculas
EQUIPMENT_REGEX = {
    nome: re.compile(rf"\b(?:{padrao})\b", re.IGNORECASE)
    for nome, padrao in EQUIPMENT_PATTERNS.items()
}


def count_equipment(exercises):
    """Conta as menções a cada equipamento, do mais para o menos falado.

    >>> ex = {"translations": [{"language": 2,
    ...       "description": "<p>Lie on the bench and hold the bar.</p><p>Use a bench.</p>"}]}
    >>> count_equipment([ex])
    [{'bench': 2}, {'barbell': 1}]
    """
    contagem = {nome: 0 for nome in EQUIPMENT_REGEX}
    for exercise in exercises:
        descricao = english_translation(exercise).get("description", "")
        texto = clean_html(descricao)
        for nome, regex in EQUIPMENT_REGEX.items():
            contagem[nome] += len(regex.findall(texto))

    # desempata por ordem alfabética
    ordenado = sorted(contagem.items(), key=lambda par: (-par[1], par[0]))
    return [{nome: total} for nome, total in ordenado if total > 0]


# alínea c) tipo de esforço
# A API não diz se um exercício é composto ou isolado, por isso
# adivinhamos pelo nome, pela descrição e pelo número de músculos.

CARDIO_RE = re.compile(
    r"\b(?:run(?:ning)?|jog(?:ging)?|sprints?|sprinting|cycling|bike|biking|treadmill"
    r"|elliptical|jump(?:ing)?[\s-]?rope|skipping|burpees?|jumping[\s-]?jacks?"
    r"|swim(?:ming)?|rowing machine|stair[\s-]?climb\w*)\b",
    re.IGNORECASE)

# \w*press apanha também nomes colados, tipo "Benchpress"
COMPOUND_RE = re.compile(
    r"\b(?:squats?|deadlifts?|\w*press(?:es)?|rows?|rowing|pull[\s-]?ups?|chin[\s-]?ups?"
    r"|dips?|lunges?|cleans?|snatch(?:es)?|thrusters?|push[\s-]?ups?|step[\s-]?ups?|jerks?"
    r"|good[\s-]?mornings?|swings?|hip[\s-]?thrusts?|pull[\s-]?downs?|high[\s-]?pulls?)\b",
    re.IGNORECASE)

# \w*curls? apanha "Hammercurls" e afins
ISOLATED_RE = re.compile(
    r"\b(?:\w*curls?|raises?|fl(?:y|ye|yes|ies)|butterfly|extensions?|kick[\s-]?backs?"
    r"|crunch(?:es)?|shrugs?|pec[\s-]?deck|pullovers?|sit[\s-]?ups?|planks?|twists?"
    r"|bridges?|push[\s-]?downs?|cross[\s-]?overs?)\b",
    re.IGNORECASE)

# alongamentos e posições estáticas
OTHER_RE = re.compile(
    r"\b(?:stretch\w*|holds?|isometric|mobility|foam[\s-]?roll\w*|hang(?:s|ing)?)\b",
    re.IGNORECASE)

DESC_COMPOUND_RE = re.compile(r"\b(?:compound|multi[\s-]?joint)\b", re.IGNORECASE)
DESC_ISOLATED_RE = re.compile(r"\b(?:isolat\w*|single[\s-]joint)\b", re.IGNORECASE)


def effort_with_reason(exercise):
    """Classifica o exercício e devolve também o motivo.

    A primeira regra que se aplicar decide: primeiro categoria e nome,
    depois descrição, e por fim o número de músculos.

    >>> ex = {"category": {"name": "Chest"}, "muscles": [{}], "muscles_secondary": [{}, {}],
    ...       "translations": [{"language": 2, "name": "Bench Press", "description": ""}]}
    >>> effort_with_reason(ex)
    ('compound', "o nome contém 'Press'")
    """
    traducao = english_translation(exercise)
    nome = traducao.get("name", "")
    descricao = clean_html(traducao.get("description", ""))
    categoria = exercise.get("category", {}).get("name", "")
    n_principais = len(exercise.get("muscles", []))
    n_total = n_principais + len(exercise.get("muscles_secondary", []))

    if categoria == "Cardio":
        return "cardio", "a categoria é Cardio"
    m = CARDIO_RE.search(nome)
    if m:
        return "cardio", f"o nome contém '{m.group()}'"
    m = COMPOUND_RE.search(nome)
    if m:
        return "compound", f"o nome contém '{m.group()}'"
    m = ISOLATED_RE.search(nome)
    if m:
        return "isolated", f"o nome contém '{m.group()}'"
    m = OTHER_RE.search(nome)
    if m:
        return "other", f"o nome contém '{m.group()}'"
    m = DESC_COMPOUND_RE.search(descricao)
    if m:
        return "compound", f"a descrição diz '{m.group()}'"
    m = DESC_ISOLATED_RE.search(descricao)
    if m:
        return "isolated", f"a descrição diz '{m.group()}'"
    if n_principais >= 2 or n_total >= 3:
        return "compound", f"trabalha {n_principais} músculo(s) principal(is) e {n_total} no total"
    if n_principais == 1 and n_total == 1:
        return "isolated", "trabalha um só músculo"
    return "other", "sem informação suficiente para classificar"


def classify_effort(exercise):
    """Devolve só o tipo (sem o motivo)."""
    tipo, _motivo = effort_with_reason(exercise)
    return tipo