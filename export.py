import csv

COLUNAS = ["group", "id", "name", "type", "category", "equipment"]


def to_csv(plano, caminho):
    """Escreve o plano num CSV e devolve quantas linhas escreveu."""
    registos = 0
    # newline="" evita linhas em branco no Windows
    with open(caminho, "w", newline="", encoding="utf-8") as ficheiro:
        writer = csv.DictWriter(ficheiro, fieldnames=COLUNAS)
        writer.writeheader()
        for grupo, exercicios in plano.items():
            for ex in exercicios:
                writer.writerow({
                    "group": grupo,
                    "id": ex["id"],
                    "name": ex["name"],
                    "type": ex["type"],
                    "category": ex["category"],
                    "equipment": "; ".join(ex["equipment"]),  # tudo numa célula
                })
                registos += 1
    return registos