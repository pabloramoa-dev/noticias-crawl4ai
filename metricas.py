"""Análise local: informe dados exportados do Insights, sem gravar credenciais."""
import csv
import sys
from collections import defaultdict
from statistics import mean

def analyze(path):
    groups = defaultdict(list)
    with open(path, encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            try:
                reach=float(row["alcance"])
                duration=float(row["duracao_seg"])
                if reach<=0 or duration<=0:
                    continue
                values={"tempo_medio_seg":float(row["tempo_medio_seg"]),
                        "percentual_medio_assistido":100*float(row["tempo_medio_seg"])/duration,
                        "compartilhamentos_por_alcance":100*float(row["compartilhamentos"])/reach,
                        "seguidores_por_alcance":100*float(row["novos_seguidores"])/reach}
                for key in ("retencao_3s_pct","conclusao_pct"):
                    if row.get(key):
                        values[key]=float(row[key])
                groups[row["gancho"]].append(values)
            except (ValueError, KeyError):
                continue
    for hook, rows in sorted(groups.items()):
        print(hook, "n =", len(rows))
        for key in sorted({key for row in rows for key in row}):
            vals=[r[key] for r in rows if key in r]
            print("  ",key,round(mean(vals),2))
        if len(rows)<5:
            print("   Amostra pequena; não interpretar como efeito causal.")
if __name__=="__main__":
    analyze(sys.argv[1])
