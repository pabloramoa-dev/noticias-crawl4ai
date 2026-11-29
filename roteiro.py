"""Build the newsroom script from the current run's verified-date candidates."""
import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

COMMENTS = (
    (r"anistia|indulto|oito de janeiro|8 de janeiro", "Na minha leitura, a oposição deve explicar quem seria alcançado pela proposta e cobrar transparência na negociação."),
    (r"emenda|orçamento|imposto|tribut|gasto", "De uma perspectiva fiscal conservadora, vale cobrar o custo da medida, de onde virá o dinheiro e como o Congresso vai fiscalizar a execução."),
    (r"câmara|senado|congresso|bancada|motta|alcolumbre", "Para a direita, a capacidade de reunir votos importa. Minha cobrança é que os acordos venham acompanhados de compromissos públicos."),
    (r"stf|supremo|justiça|ministro", "Na minha leitura, esse tema exige respeito à separação de Poderes, decisões bem fundamentadas e critérios claros, aplicados da mesma forma a todos."),
    (r"uti|hospital|saúde|alta médica|internação", "Aqui, mesmo com o interesse dos eleitores de direita, minha referência é o boletim médico. A recuperação deve ser acompanhada sem especulação."),
    (r"eleiç|candid|alianç|partido", "Para o eleitor de direita, vale observar os compromissos assumidos e cobrar que as lideranças expliquem como pretendem colocá-los em prática."),
)
FALLBACK = "Na minha leitura, cabe à direita explicar quais medidas concretas defende e dar transparência aos próximos passos."


def clean(text):
    text = " ".join(text.split())
    return re.sub(r"\s*(?:Leia (?:mais|na Gazeta do Povo)|Clique aqui)[.!]?$", "", text, flags=re.I).strip()


def build(report):
    stories = report["noticias"][:5]
    if not stories:
        raise ValueError("A edição precisa de pelo menos uma pauta elegível.")
    date = datetime.fromisoformat(report["coleta"]).astimezone(ZoneInfo("America/Sao_Paulo"))
    count = {1: "uma pauta", 2: "duas pautas", 3: "três pautas", 4: "quatro pautas", 5: "cinco pautas"}
    lines = [dict(cena="abertura", quem="bia",
                  fala=f"Direita na Pauta. Eu sou Bia. Nesta edição, {count[len(stories)]} sobre a direita brasileira, com análise do Bira.")]
    for story in stories:
        title = clean(story["titulo"])
        source = story["fonte"]
        summary = clean(story["resumo"]).rstrip(".!? ")
        if len(summary) < 25 or summary.casefold() == title.casefold():
            summary = title.rstrip(".!? ")
        summary = re.sub(r"\b8 de janeiro\b", "oito de janeiro", summary, flags=re.I)
        comment = next((comment for term, comment in COMMENTS if re.search(term, title, re.I)), FALLBACK)
        lines.extend([
            dict(cena="cartaz", quem="bia", rotulo="BIA • NOTÍCIA", nome=title,
                 fonte=source, fala=f"Segundo {source}, {summary[:1].lower() + summary[1:]}."),
            dict(cena="cartaz", quem="bira", rotulo="BIRA • OPINIÃO", nome=title,
                 fonte="Comentário de direita", fala=comment),
        ])
    lines.append(dict(cena="cta", quem="bia", chamada="DIREITA NA PAUTA",
                      sub="Notícias com Bia • Comentários com Bira",
                      fala="Esse foi o Direita na Pauta. Obrigada pela companhia e até a próxima."))
    return dict(tipo="aviso", apresenta="bia", titulo="DIREITA NA PAUTA",
                etiquetas=["POLÍTICA", date.strftime("%d/%m")], selo="NOTÍCIAS",
                trilha=True, falas=lines, legenda="Direita na Pauta. Notícias e comentários. {arroba}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("boletim", type=Path)
    parser.add_argument("saida", type=Path)
    args = parser.parse_args()
    report = json.loads(args.boletim.read_text(encoding="utf-8"))
    args.saida.write_text(yaml.safe_dump(build(report), allow_unicode=True, sort_keys=False), encoding="utf-8")


if __name__ == "__main__":
    main()
