import json
from typing import Optional

import typer

import api
import export
import processing
import workout as plano_treino

app = typer.Typer(help="CLI para pesquisar exercícios físicos na API wger.")


@app.callback()
def main():
    """CLI para pesquisar exercícios físicos na API wger."""
    # sem isto o typer trata o único comando como o comando por defeito


def print_json(dados):
    typer.echo(json.dumps(dados, indent=4, ensure_ascii=False))


def erro_e_sair(mensagem):
    typer.echo(f"Erro: {mensagem}", err=True)
    raise typer.Exit(code=1)


# a) top
@app.command()
def top(n: int = typer.Argument(..., min=1, help="Número de exercícios a mostrar")):
    """Lista os N exercícios mais recentes."""
    try:
        # "-created" ordena do mais recente para o mais antigo
        exercicios = api.get_exercises({"ordering": "-created"}, max_results=n)
    except api.APIError as erro:
        erro_e_sair(erro)

    print_json([processing.summarize(ex) for ex in exercicios])


# b) search
@app.command()
def search(
    termo: str = typer.Argument(..., help="Músculo ou categoria (ex.: biceps, chest)"),
    n: int = typer.Argument(..., min=1, help="Número máximo de resultados"),
    categoria: Optional[str] = typer.Option(
        None, "--categoria", "-c",
        help="Categoria a combinar com um músculo (ex.: search biceps 5 --categoria arms)"),
):
    """Pesquisa exercícios por músculo e/ou categoria."""
    try:
        filtro = api.resolve_filter(termo)
        if categoria:
            # juntar uma categoria ao músculo
            extra = api.resolve_filter(categoria)
            if "category" not in extra:
                raise api.APIError(f"'{categoria}' não é uma categoria.")
            if "category" in filtro:
                raise api.APIError("Para combinar, o termo tem de ser um músculo e --categoria uma categoria.")
            filtro.update(extra)
        exercicios = api.get_exercises(filtro, max_results=n)
    except api.APIError as erro:
        typer.echo(f"Erro: {erro}", err=True)
        raise typer.Exit(code=1)

    print_json([processing.summarize(ex) for ex in exercicios])


# c) type
@app.command("type")
def effort_type(
    exercise_id: int = typer.Argument(..., help="Id do exercício (ex.: 73)"),
    motivo: bool = typer.Option(False, "--motivo", "-m", help="Mostra também porque foi classificado assim"),
):
    """Diz se um exercício é compound, isolated, cardio ou other."""
    # a função chama-se effort_type porque "type" já existe no Python
    try:
        exercicio = api.get_exercise(exercise_id)
    except api.NotFoundError:
        typer.echo(f"Erro: não existe nenhum exercício com o id {exercise_id}.", err=True)
        raise typer.Exit(code=1)
    except api.APIError as erro:
        typer.echo(f"Erro: {erro}", err=True)
        raise typer.Exit(code=1)

    tipo, razao = processing.effort_with_reason(exercicio)
    typer.echo(f"{tipo} ({razao})" if motivo else tipo)


# d) equipment
@app.command()
def equipment(categoria: str = typer.Argument(..., help="Categoria (ex.: chest, back, legs)")):
    """Conta as menções a equipamento nas descrições de uma categoria."""
    try:
        filtro = api.resolve_filter(categoria)
        exercicios = api.get_exercises(filtro)
    except api.APIError as erro:
        typer.echo(f"Erro: {erro}", err=True)
        raise typer.Exit(code=1)

    print_json(processing.count_equipment(exercicios))


# e) workout
@app.command()
def workout(
    grupos: str = typer.Argument(..., help="Músculos/categorias separados por vírgula (ex.: biceps,back)"),
    tipo: str = typer.Argument(..., help="compound, isolated ou any (sem filtro)"),
    n: int = typer.Argument(..., min=1, help="Número máximo de exercícios por músculo/categoria"),
    csv: Optional[str] = typer.Option(None, "--csv", help="Exporta o plano para este ficheiro CSV"),
):
    """Gera um plano de treino (junta as alíneas b e c)."""
    lista = plano_treino.parse_groups(grupos)
    if not lista:
        typer.echo("Erro: indique pelo menos um músculo ou categoria.", err=True)
        raise typer.Exit(code=1)
    try:
        plano = plano_treino.build_plan(lista, tipo.lower(), n)
    except (api.APIError, ValueError) as erro:
        typer.echo(f"Erro: {erro}", err=True)
        raise typer.Exit(code=1)

    # o aviso vai para o stderr para não estragar o JSON
    for grupo, exercicios in plano.items():
        if len(exercicios) < n:
            typer.echo(f"Aviso: '{grupo}' só tem {len(exercicios)} exercício(s) do tipo {tipo}.", err=True)

    if csv:
        try:
            total = export.to_csv(plano, csv)
        except OSError as erro:
            typer.echo(f"Erro ao escrever '{csv}': {erro}", err=True)
            raise typer.Exit(code=1)
        typer.echo(f"Ficheiro exportado: {csv} ({total} registos)")
    else:
        print_json(plano)


if __name__ == "__main__":
    app()