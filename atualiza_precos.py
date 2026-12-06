"""Atualiza precos.json a partir do portal da CAIXA.

Rode na pasta do projeto, onde o portal responde:
    python atualiza_precos.py

Depois publique:
    git add precos.json
    git commit -m "Atualiza precos base"
    git push
"""
import json
import os
import sys
from datetime import date
from math import comb

from Funcoes import (MINIMO_POR_TIPO, OPCOES_POR_TIPO,
                     _baixa_html, _extrai_precos, formata_reais)

ALVOS = [
    ("LotoFacil", 1, "https://loterias.caixa.gov.br/Paginas/Lotofacil.aspx"),
    ("MegaSena", 2, "https://loterias.caixa.gov.br/Paginas/Mega-Sena.aspx"),
    ("Dia de Sorte", 3, "https://loterias.caixa.gov.br/Paginas/Dia-de-Sorte.aspx"),
]

CAMINHO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "precos.json")


def converte_valor(texto):
    """'R$ 2.856,00' -> 2856.0"""
    limpo = texto.replace("R$", "").replace(".", "").replace(",", ".").strip()
    return float(limpo)


def main():
    bases = {}
    problemas = []

    for nome, tipo, url in ALVOS:
        print(f"\n=== {nome} ===")
        try:
            site = _baixa_html(url)
            lidos = _extrai_precos(site)
        except Exception as e:
            problemas.append(f"{nome}: falha ao acessar o portal ({e})")
            continue

        if not lidos:
            problemas.append(f"{nome}: tabela de precos nao localizada na pagina")
            continue

        opcoes = OPCOES_POR_TIPO[tipo]
        menor = opcoes[0]

        if not lidos.get(menor):
            problemas.append(f"{nome}: preco da aposta minima ({menor} numeros) nao encontrado")
            continue

        preco_base = converte_valor(lidos[menor])
        calculados = {q: formata_reais(preco_base * comb(int(q), MINIMO_POR_TIPO[tipo]))
                      for q in opcoes}

        divergentes = []
        for q in opcoes:
            lido = lidos.get(q)
            igual = lido == calculados[q]
            print(f"  {'OK ' if igual else '!! '}{q:>2} numeros | portal {str(lido):>14} | calculado {calculados[q]:>14}")
            if lido and not igual:
                divergentes.append(q)

        if divergentes:
            problemas.append(
                f"{nome}: portal nao segue a formula em {', '.join(divergentes)}. "
                "Confira manualmente antes de publicar."
            )
            continue

        bases[tipo] = round(preco_base, 2)

    if problemas:
        print("\n--- Pendencias ---")
        for p in problemas:
            print("  !", p)

    if not bases:
        print("\nNada alterado: precos.json mantido como esta.")
        return 1

    atual = {}
    if os.path.exists(CAMINHO):
        try:
            with open(CAMINHO, encoding="utf-8") as f:
                atual = json.load(f)
        except Exception:
            atual = {}

    anteriores = atual.get("bases", {})
    novas = {str(k): v for k, v in anteriores.items()}
    for tipo, valor in bases.items():
        antes = anteriores.get(str(tipo))
        if antes is not None and float(antes) != valor:
            print(f"  -> tipo {tipo}: {antes} virou {valor}")
        novas[str(tipo)] = valor

    conteudo = {"atualizado_em": date.today().isoformat(), "bases": novas}

    with open(CAMINHO, "w", encoding="utf-8") as f:
        json.dump(conteudo, f, ensure_ascii=False, indent=2)

    print(f"\nGravado em {CAMINHO}")
    print(json.dumps(conteudo, ensure_ascii=False, indent=2))
    print('\nPublique: git add precos.json && git commit -m "Atualiza precos base" && git push')
    return 0


if __name__ == "__main__":
    sys.exit(main())