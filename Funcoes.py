import os
import re
import time

import requests
from bs4 import BeautifulSoup

WIDTH = 600
HEIGHT = 400

MES = ['JANEIRO', 'FEVEREIRO', 'MARÇO', 'ABRIL', 'MAIO', 'JUNHO',
       'JULHO', 'AGOSTO', 'SETEMBRO', 'OUTUBRO', 'NOVEMBRO', 'DEZEMBRO']

caminho = os.getcwd()

opcoes_LotoFacil = ['15', '16', '17', '18', '19', '20']
opcoes_Megasena = ['6', '7', '8', '9', '10', '11', '12', '13', '14',
                   '15', '16', '17', '18', '19', '20']
opcoes_DiaDeSorte = ['7', '8', '9', '10', '11', '12', '13', '14', '15']

opcoes = opcoes_LotoFacil.copy()

cor = '#1f6aa5'

headers = {
    "User-Agent": ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                   'AppleWebKit/537.36 (KHTML, like Gecko) '
                   'Chrome/131.0.0.0 Safari/537.36')
}

dic_dados = {}

# ------------------------------------------------------------------ #
# Probabilidades fixas (nao mudam de concurso para concurso)
# ------------------------------------------------------------------ #
PROBABILIDADES = {
    1: ["1 em 3.268.760", "1 em 204.298", "1 em 24.035",
        "1 em 4.006", "1 em 843", "1 em 211"],
    2: ["1 em 50.063.860", "1 em 7.151.980", "1 em 1.797.995",
        "1 em 595.998", "1 em 238.399", "1 em 108.363",
        "1 em 54.182", "1 em 29.175", "1 em 16.671",
        "1 em 10.003", "1 em 6.252", "1 em 4.045",
        "1 em 2.697", "1 em 1.845", "1 em 1.292"],
    3: ["1 em 2.629.575", "1 em 328.696", "1 em 73.043",
        "1 em 21.913", "1 em 7.968", "1 em 3.320",
        "1 em 1.532", "1 em 766", "1 em 408"],
}

OPCOES_POR_TIPO = {1: opcoes_LotoFacil, 2: opcoes_Megasena, 3: opcoes_DiaDeSorte}

RE_VALOR = re.compile(r"R\$\s*\d{1,3}(?:\.\d{3})*,\d{2}")
RE_NUMEROS = re.compile(r"^(\d{1,2})\s*n[uú]meros?\b", re.IGNORECASE)
RE_SO_NUMERO = re.compile(r"^\d{1,2}$")

QTDS_VALIDAS = range(6, 21)


def _limpa(texto):
    """Remove espacos especiais e caracteres invisiveis que a CAIXA injeta."""
    if texto is None:
        return ""
    for ruim in ("\u200b", "\u200e", "\u200f", "\xa0"):
        texto = texto.replace(ruim, " " if ruim == "\xa0" else "")
    return " ".join(texto.split())


def _celulas(tr):
    """Texto limpo das celulas de uma linha da tabela."""
    return [c for c in (_limpa(t.get_text(" ", strip=True))
                        for t in tr.find_all(["td", "th"])) if c]


def _quantidade(celula):
    """Devolve a quantidade de numeros de uma celula, se houver.

    Aceita '15' e tambem '15 números' ou '7 números + 1 Mês de Sorte'.
    """
    if RE_SO_NUMERO.fullmatch(celula):
        qtd = int(celula)
        return str(qtd) if qtd in QTDS_VALIDAS else None

    encontrado = RE_NUMEROS.match(celula)
    if encontrado:
        qtd = int(encontrado.group(1))
        return str(qtd) if qtd in QTDS_VALIDAS else None

    return None


def _valor(celula):
    """Devolve o valor monetario de uma celula, se houver."""
    encontrado = RE_VALOR.search(celula)
    return " ".join(encontrado.group(0).split()) if encontrado else None


def _par_da_linha(tr):
    """Devolve (quantidade, valor) de uma linha, ou (None, None)."""
    celulas = _celulas(tr)
    if not celulas:
        return None, None

    qtd = next((q for q in (_quantidade(c) for c in celulas) if q), None)
    valor = next((v for v in (_valor(c) for c in celulas) if v), None)
    return qtd, valor


def _tabela_de_precos(site):
    """Escolhe a tabela de precos pelo conteudo, sem depender de id ou posicao."""
    candidatas = []

    for tab in site.find_all("table"):
        texto_tabela = _limpa(tab.get_text(" ", strip=True)).lower()

        # tabela de boloes usa os mesmos numeros e valores em R$: fica de fora
        if "cota" in texto_tabela:
            continue

        pontos = 0
        if "valor de aposta" in texto_tabela:
            pontos += 100

        for tr in tab.find_all("tr"):
            qtd, valor = _par_da_linha(tr)
            if qtd and valor:
                pontos += 1

        if pontos >= 2:
            candidatas.append((pontos, tab))

    if not candidatas:
        return None

    candidatas.sort(key=lambda par: par[0], reverse=True)
    return candidatas[0][1]


def _extrai_precos(site):
    """Devolve {quantidade_de_numeros: 'R$ xx,xx'} lido da tabela de precos."""
    tab = _tabela_de_precos(site)
    if tab is None:
        return {}

    precos = {}
    for tr in tab.find_all("tr"):
        qtd, valor = _par_da_linha(tr)
        if qtd and valor and qtd not in precos:
            precos[qtd] = valor

    return precos


def _preenche_precos(tipo, site):
    """Grava os precos em dic_dados e devolve as quantidades nao encontradas."""
    precos = _extrai_precos(site)

    if not precos:
        resumo = []
        for indice, tab in enumerate(site.find_all("table")):
            linhas = tab.find_all("tr")
            amostra = " // ".join(" | ".join(_celulas(tr)[:8]) for tr in linhas[:3])
            resumo.append(f"[{indice}] {len(linhas)} linhas: {amostra}")

        raise RuntimeError(
            f"Tabela de precos nao localizada (tipo {tipo}). "
            f"Tabelas na pagina: {len(site.find_all('table'))} ==> "
            + " ~~~~ ".join(resumo)
        )

    opcoes_tipo = OPCOES_POR_TIPO[tipo]
    probabilidades = PROBABILIDADES[tipo]
    faltando = []

    for posicao, qtd in enumerate(opcoes_tipo):
        valor = precos.get(qtd)
        if not valor:
            faltando.append(qtd)
            continue

        if posicao < len(probabilidades):
            probabilidade = probabilidades[posicao]
        else:
            probabilidade = "N/D"

        dic_dados[f"{tipo}_{qtd}"] = [valor, probabilidade]

    return faltando


def _baixa_html(url):
    requisicao = requests.get(url, headers=headers, timeout=30)
    requisicao.raise_for_status()

    if requisicao.encoding is None or requisicao.encoding.lower() in ("iso-8859-1", "ascii"):
        requisicao.encoding = requisicao.apparent_encoding or "utf-8"

    return BeautifulSoup(requisicao.text, "html.parser")


def BuscaPrecoLotoFacil(url):
    return _preenche_precos(1, _baixa_html(url))


def BuscaPrecoMegaSena(url):
    return _preenche_precos(2, _baixa_html(url))


def BuscaPrecoDiaDeSorte(url):
    return _preenche_precos(3, _baixa_html(url))


def ConstroiDicionario(intervalo=1.0):
    """Le as tres paginas da CAIXA. Devolve {} se tudo der certo."""
    alvos = [
        ("LotoFacil", r"https://loterias.caixa.gov.br/Paginas/Lotofacil.aspx",
         BuscaPrecoLotoFacil),
        ("MegaSena", r"https://loterias.caixa.gov.br/Paginas/Mega-Sena.aspx",
         BuscaPrecoMegaSena),
        ("Dia de Sorte", r"https://loterias.caixa.gov.br/Paginas/Dia-de-Sorte.aspx",
         BuscaPrecoDiaDeSorte),
    ]

    erros = {}

    for nome, url, funcao in alvos:
        for tentativa in (1, 2, 3):
            try:
                faltando = funcao(url)
                if faltando:
                    erros[nome] = "precos nao encontrados para: " + ", ".join(faltando)
                break
            except Exception as e:
                if tentativa == 3:
                    erros[nome] = str(e)
                    print(f"[ConstroiDicionario] {nome}: {e}")
                else:
                    time.sleep(intervalo * tentativa)

        time.sleep(intervalo)

    return erros


def PegaNoJogos(tipo):
    if tipo == 1:
        lista = opcoes_LotoFacil.copy()
    elif tipo == 2:
        lista = opcoes_Megasena
    else:
        lista = opcoes_DiaDeSorte

    return lista


def FormataValor(Valor, dt):
    try:
        fat = float(Valor)
        fat = f'{fat:,.2f}'
        fat = fat.replace('.', '_').replace(',', '.').replace('_', ',')
        fat = 'R$ ' + fat
        return f'Estimado em {dt} : {fat:<18}                 '
    except Exception:
        return 'Não determinado                             '


# ------------------------------------------------------------------ #
# Referencia historica (podem estar desatualizados: a leitura real
# dos precos vem da tabela da pagina da CAIXA).
# {"Chave":"1_15","Preço":"R$ 3,00","Probabilidade":"1 em 3.268.760"}
# {"Chave":"1_16","Preço":"R$ 48,00","Probabilidade":"1 em 204.298"}
# {"Chave":"1_17","Preço":"R$ 408,00","Probabilidade":"1 em 24.035"}
# {"Chave":"1_18","Preço":"R$ 2.448,00","Probabilidade":"1 em 4.006"}
# {"Chave":"1_19","Preço":"R$ 11.628,00","Probabilidade":"1 em 843"}
# {"Chave":"1_20","Preço":"R$ 46.512,00","Probabilidade":"1 em 211"}
# {"Chave":"2_6","Preço":"R$ 5,00","Probabilidade":"1 em 50.063.860"}
# {"Chave":"2_7","Preço":"R$ 35,00","Probabilidade":"1 em 7.151.980"}
# {"Chave":"2_8","Preço":"R$ 140,00","Probabilidade":"1 em 1.797.995"}
# {"Chave":"2_9","Preço":"R$ 420,00","Probabilidade":"1 em 595.998"}
# {"Chave":"2_10","Preço":"R$ 1.050,00","Probabilidade":"1 em 238.399"}
# {"Chave":"2_11","Preço":"R$ 2.310,00","Probabilidade":"1 em 108.363"}
# {"Chave":"2_12","Preço":"R$ 4.620,00","Probabilidade":"1 em 54.182"}
# {"Chave":"2_13","Preço":"R$ 8.580,00","Probabilidade":"1 em 29.175"}
# {"Chave":"2_14","Preço":"R$ 15.105,00","Probabilidade":"1 em 16.671"}
# {"Chave":"2_15","Preço":"R$ 25.025,00","Probabilidade":"1 em 10.003"}
# {"Chave":"2_16","Preço":"R$ 40.040,00","Probabilidade":"1 em 6.252"}
# {"Chave":"2_17","Preço":"R$ 61.880,00","Probabilidade":"1 em 4.045"}
# {"Chave":"2_18","Preço":"R$ 92.820,00","Probabilidade":"1 em 2.697"}
# {"Chave":"2_19","Preço":"R$ 135.660,00","Probabilidade":"1 em 1.845"}
# {"Chave":"2_20","Preço":"R$ 193.800,00","Probabilidade":"1 em 1.292"}
# {"Chave":"3_7","Preço":"R$ 2,50","Probabilidade":"1 em 2.629.575"}
# {"Chave":"3_8","Preço":"R$ 20,00","Probabilidade":"1 em 328.696"}
# {"Chave":"3_9","Preço":"R$ 90,00","Probabilidade":"1 em 73.043"}
# {"Chave":"3_10","Preço":"R$ 300,00","Probabilidade":"1 em 21.913"}
# {"Chave":"3_11","Preço":"R$ 825,00","Probabilidade":"1 em 7.968"}
# {"Chave":"3_12","Preço":"R$ 1.980,00","Probabilidade":"1 em 3.320"}
# {"Chave":"3_13","Preço":"R$ 4.290,00","Probabilidade":"1 em 1.532"}
# {"Chave":"3_14","Preço":"R$ 8.580,00","Probabilidade":"1 em 766"}
# {"Chave":"3_15","Preço":"R$ 16.087,50","Probabilidade":"1 em 408"}