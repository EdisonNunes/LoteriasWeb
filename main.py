# pip install streamlit
# pip install pillow
# pip install openpyxl
# pip install beautifulsoup4
import glob
import os
import random
import time
from pathlib import Path

import openpyxl
import pandas as pd
import requests
import streamlit as st
from PIL import Image

from Funcoes import *
from styles import inject_css

TOTAL_LINHAS_PRECALCULADAS = {
    1: 16 * 100000 + 65099,  # tipo 1: LotoFácil
    3: 24 * 100000 + 6651,   # tipo 3: Dia de Sorte
}

HEADERS_API = {
    "User-Agent": ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                   'AppleWebKit/537.36 (KHTML, like Gecko) '
                   'Chrome/131.0.0.0 Safari/537.36'),
    "Accept": "application/json",
}

# ----- Funções utilitárias -----
def mostrar_bolas_com_imagem(lista_numeros, caminho_fotos="Fotos", colunas_por_linha=6):
    lista_sem_zeros = [str(int(n)) for n in lista_numeros if n is not None]
    imagens = []
    for num in lista_sem_zeros:
        caminho_img = os.path.join(caminho_fotos, f"{num}.png")
        if os.path.exists(caminho_img):
            imagens.append(Image.open(caminho_img))
        else:
            st.warning(f"Imagem não encontrada para o número: {num}")
    for i in range(0, len(imagens), colunas_por_linha):
        cols = st.columns(colunas_por_linha)
        for j, img in enumerate(imagens[i:i+colunas_por_linha]):
            with cols[j]:
                img_reduzida = img.resize((80, 80))
                st.image(img_reduzida)

def FormataValor(valor, data=None):
    try:
        valor = float(valor.replace(",", "."))
        return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return valor

def encontrar_arquivos_combina(pasta_destino):
    try:
        arquivos = glob.glob(os.path.join(pasta_destino, "*Combina*"))
        return arquivos
    except Exception as e:
        st.error(f"Erro ao buscar arquivos: {e}")
        return []

def obter_linha_eficiente(linha, caminho_arquivo):
    try:
        wb = openpyxl.load_workbook(caminho_arquivo, read_only=True)
        ws = wb.active
        values = [cell.value for cell in next(ws.iter_rows(min_row=linha + 2, max_row=linha + 2))]
        return values
    except Exception as e:
        st.error(f"Erro ao ler linha {linha} de {caminho_arquivo}: {e}")
        return None

def sorteio_orientado(tipo, qtd, total_linhas=None):
    try:
        if tipo == 2:
            return None, None  # MegaSena não tem base de combinações
        if total_linhas is None:
            return None, None  # evita depender de contagem dinâmica
        linha_aleatoria = random.randint(0, total_linhas - 1)
        planilha, linha = divmod(linha_aleatoria, 100000)
        nome_arquivo = 'Combina_' + str(planilha + 1).zfill(3) + '.xlsx'
        if tipo == 1:
            caminho_arquivo = os.path.join('Combinacoes', 'LotoFacil', nome_arquivo)
        if tipo == 3:
            caminho_arquivo = os.path.join('Combinacoes', 'DiaSorte', nome_arquivo)
        if linha < 2:
            linha = 2
        df = pd.read_excel(caminho_arquivo, skiprows=linha - 2, nrows=1, engine="openpyxl")
        print(df, linha_aleatoria, linha)
        numeros = df.iloc[0].tolist()
        numeros = [int(n) for n in numeros if pd.notna(n)]
        formatado = f"{linha_aleatoria:,}"
        formatado = formatado.replace(",", ".")
        return numeros, formatado
    except Exception as e:
        print("Erro no sorteio orientado:", e)
        return None, None

def gerar_numeros_simples(tipo, qtd):
    if tipo == 1:
        max_n = 25
    elif tipo == 2:
        max_n = 60
    else:
        max_n = 31
    return sorted(random.sample(range(1, max_n + 1), int(qtd)))

def formatar_premio(premio):
    try:
        valor = premio["valorPremio"]
        ganhadores = premio["numeroDeGanhadores"]
        desc = premio["descricaoFaixa"]
        valor_formatado = f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        ganhadores_formatado = f"{ganhadores:,.0f}".replace(",", ".")
        linha = f"{ganhadores_formatado:>13} Ganhador(es) com {desc:<12}   Valor : {valor_formatado}"
        return linha
    except Exception as e:
        return f"Erro ao formatar: {e}"

def mostrar_faixas_premiacao(lista_rateio):
    st.subheader("🎁 Faixas de premiação")
    for faixa in lista_rateio:
        texto = formatar_premio(faixa)
        st.markdown(f"- {texto}")

MESES_POR_EXTENSO = {
    "JAN": "Janeiro",
    "FEV": "Fevereiro",
    "MAR": "Março",
    "ABR": "Abril",
    "MAI": "Maio",
    "JUN": "Junho",
    "JUL": "Julho",
    "AGO": "Agosto",
    "SET": "Setembro",
    "OUT": "Outubro",
    "NOV": "Novembro",
    "DEZ": "Dezembro",
}


def nome_mes_extenso(mes):
    """Devolve o mês por extenso a partir de 'FEV', 'fev' ou 'Fevereiro'."""
    if not mes:
        return ""
    limpo = str(mes).replace("\x00", "").strip().upper()
    if not limpo:
        return ""
    if limpo in MESES_POR_EXTENSO:
        return MESES_POR_EXTENSO[limpo]
    return limpo.title()

# ---------- Fontes de resultado ----------
CHAVES_JOGO = {1: "lotofacil", 2: "megasena", 3: "diadesorte"}
TIPOS_JOGO = {1: "LOTO_FACIL", 2: "MEGA_SENA", 3: "DIA_DE_SORTE"}

def _iso_para_br(data_iso):
    """Converte '2026-12-06' em '06/12/2026'. Devolve o original se não casar."""
    if isinstance(data_iso, str) and len(data_iso) == 10 and data_iso[4] == "-":
        ano, mes, dia = data_iso.split("-")
        return f"{dia}/{mes}/{ano}"
    return data_iso or ""

def _normaliza_lotoquant(bruto, tipo):
    d = bruto.get("dados") or {}
    numero = d.get("concurso")
    if not numero:
        raise ValueError("resposta sem o campo concurso")

    premios = []
    for p in d.get("premios") or []:
        faixa = p.get("faixa")
        descricao = "Mês da Sorte" if (tipo == 3 and faixa == 5) else f"{faixa} acertos"
        premios.append({
            "descricaoFaixa": descricao,
            "faixa": faixa,
            "numeroDeGanhadores": p.get("ganhadores") or 0,
            "valorPremio": (p.get("valor_centavos") or 0) / 100.0,
        })

    return {
        "numero": numero,
        "dataApuracao": _iso_para_br(d.get("data")),
        "dataProximoConcurso": _iso_para_br(d.get("proxima_data")),
        "valorEstimadoProximoConcurso": (d.get("premio_estimado_centavos") or 0) / 100.0,
        "tipoJogo": TIPOS_JOGO[tipo],
        "listaDezenas": [f"{int(n):02d}" for n in (d.get("dezenas") or [])],
        "listaRateioPremio": premios,
        "nomeTimeCoracaoMesSorte": (d.get("extra") or {}).get("mes") or "",
        "acumulado": d.get("acumulou"),
    }

def _normaliza_loterias_api(bruto, tipo):
    numero = bruto.get("concurso")
    if not numero:
        raise ValueError("resposta sem o campo concurso")

    premios = []
    for p in bruto.get("premiacoes") or []:
        premios.append({
            "descricaoFaixa": p.get("descricao") or f"Faixa {p.get('faixa')}",
            "faixa": p.get("faixa"),
            "numeroDeGanhadores": p.get("ganhadores") or 0,
            "valorPremio": p.get("valorPremio") or 0.0,
        })

    return {
        "numero": numero,
        "dataApuracao": bruto.get("data") or "",
        "dataProximoConcurso": bruto.get("dataProximoConcurso") or "",
        "valorEstimadoProximoConcurso": bruto.get("valorEstimadoProximoConcurso") or 0.0,
        "tipoJogo": TIPOS_JOGO[tipo],
        "listaDezenas": [f"{int(n):02d}" for n in (bruto.get("dezenas") or [])],
        "listaRateioPremio": premios,
        "nomeTimeCoracaoMesSorte": bruto.get("mesSorte") or "",
        "acumulado": bruto.get("acumulou"),
    }

def obter_resultado_api(tipo, concurso=None, silencioso=True):
    """Busca um resultado tentando, nesta ordem: CAIXA, LOTOQUANT e loterias-api.

    A CAIXA recusa requisição vinda de servidor (403), então na nuvem a resposta
    vem das fontes seguintes. As três devolvem o mesmo dicionário, com os nomes
    de campo que a interface já usa.
    """
    chave = CHAVES_JOGO[tipo]

    fontes = []
    if not st.session_state.get("caixa_bloqueada", False):
        base = f"https://servicebus2.caixa.gov.br/portaldeloterias/api/{chave}"
        fontes.append(("CAIXA", (base + f"/{concurso}") if concurso else base, None))

    base = f"https://lotoquant.com.br/v1/resultados/{chave}"
    fontes.append(("LOTOQUANT", (base + f"/{concurso}") if concurso else base, _normaliza_lotoquant))

    base = f"https://loteriascaixa-api.herokuapp.com/api/{chave}"
    fontes.append(("loterias-api", (base + f"/{concurso}") if concurso else base + "/latest", _normaliza_loterias_api))

    erros = []
    for nome, url, normalizador in fontes:
        try:
            resposta = requests.get(url=url, headers=HEADERS_API, timeout=10)
            resposta.raise_for_status()
            bruto = resposta.json()
            dados = bruto if normalizador is None else normalizador(bruto, tipo)
        except Exception as e:
            erros.append(f"{nome}: {type(e).__name__}: {e}")
            if nome == "CAIXA" and "403" in str(e):
                st.session_state["caixa_bloqueada"] = True
            continue

        if dados.get("numero"):
            st.session_state["resultado_fonte"] = nome
            return dados

        erros.append(f"{nome}: resposta sem número de concurso")

    if silencioso:
        print("[obter_resultado_api] " + " | ".join(erros))
        return {}
    raise RuntimeError(" | ".join(erros))


# ---------- Configuração da página ----------
st.set_page_config(page_title="Sorteio da Sorte", layout="centered")
inject_css()

hide_streamlit_style = """
    <style>
    button[title="Open GitHub"] {display: none;}
    button[title="Edit this app"] {display: none;}
    [data-testid="stToolbar"] {display: none;}
    </style>
"""
st.markdown(hide_streamlit_style, unsafe_allow_html=True)

# ---------- Carga única das tabelas de preços ----------
if "dic_dados" not in st.session_state:
    st.session_state.dic_dados = {}
    st.session_state.precos_carregados = False

if not st.session_state.get("precos_carregados", False):
    with st.spinner("Carregando tabela de preços da CAIXA..."):
        erros_precos = ConstroiDicionario()

    st.session_state.dic_dados = dic_dados.copy()
    st.session_state.precos_carregados = True

    atualizado_em = precos_atualizado_em()
    if atualizado_em:
        st.caption(f"Tabela de preços: referência de {atualizado_em}")

    if erros_precos:
        st.warning(
            "Não foi possível ler a tabela de preços da CAIXA para: "
            + ", ".join(erros_precos.keys())
            + ". Os valores ficam como N/D até a próxima carga."
        )

# ---------- Interface ----------
st.title("🎯 LOTERIAS NUNES 🎯")

if "tempos_anteriores" not in st.session_state:
    st.session_state.tempos_anteriores = {1: 200.0, 2: 1.0, 3: 200.0}

# st.tabs só aceita key/default a partir da 1.50; aqui a seção é controlada
# por um radio com key, que preserva a aba ativa entre reruns em qualquer versão.
opcoes_aba = ["🔢 Sortear", "📅 Histórico de Resultados"]
secao = st.radio(
    "Seção",
    opcoes_aba,
    horizontal=True,
    key="secao_ativa",
    label_visibility="collapsed",
)

if secao == opcoes_aba[0]:
    tipo_jogo = st.radio("Escolha o tipo de jogo", ["LotoFácil", "MegaSena", "Dia de Sorte"], horizontal=True)
    if tipo_jogo == "LotoFácil":
        tipo = 1
        opcoes = opcoes_LotoFacil
    elif tipo_jogo == "MegaSena":
        tipo = 2
        opcoes = opcoes_Megasena
    else:
        tipo = 3
        opcoes = opcoes_DiaDeSorte

    container = st.container(border=False)
    with container:
        col1, col2, col3 = st.columns([1, 1, 2])
        with col1:
            qtd = st.selectbox("Total de Números", options=opcoes)
        with col2:
            if ((tipo == 1 and qtd == opcoes[0]) or (tipo == 3 and qtd == opcoes[0])):
                st.markdown(
                    f'<div style="text-align: left; color: orange;"><h5>Pesquisa em combinações</h5></div>',
                    unsafe_allow_html=True
                )

    # Info da aposta
    chave_aposta = f"{tipo}_{qtd}"
    dados_aposta = st.session_state.dic_dados.get(chave_aposta) or ["N/D", "N/D"]
    valor_aposta = dados_aposta[0] if len(dados_aposta) > 0 else "N/D"
    probabilidade = dados_aposta[1] if len(dados_aposta) > 1 else "N/D"

    resultado = obter_resultado_api(tipo) or {}
    data_prox = resultado.get('dataProximoConcurso', 'N/D')
    valor_estimado = FormataValor(str(resultado.get('valorEstimadoProximoConcurso', 0)), data_prox)
    texto = f'Data do Sorteio 👉 {data_prox}'
    st.markdown(f'<div style="text-align: left; color: lightgray;"><h5>{texto}</h5></div>', unsafe_allow_html=True)

    container = st.container(border=True)
    with container:
        col1, col2, col3 = st.columns([1, 1, 1])
        with col1:
            st.markdown("**💰 Valor da aposta**")
            st.markdown(f'<div style="text-align: center;"><h5>{valor_aposta}</h5></div>', unsafe_allow_html=True)
        with col2:
            st.markdown("**🎯 Probabilidade**")
            st.markdown(f'<div style="text-align: center;"><h5>{probabilidade}</h5></div>', unsafe_allow_html=True)
        with col3:
            st.markdown("**🏆 Prêmio estimado**")
            st.markdown(f'<div style="text-align: center; color: orange;"><h5>{valor_estimado}</h5></div>', unsafe_allow_html=True)

    # Placeholders dinâmicos
    msg_placeholder = st.empty()
    bolas_placeholder = st.empty()
    tempo_placeholder = st.empty()
    mes_placeholder = st.empty()

    if st.button("🎲 Sortear Números"):
        msg_placeholder.empty()
        bolas_placeholder.empty()
        tempo_placeholder.empty()
        mes_placeholder.empty()

        with st.spinner("Processando sorteio..."):
            if (int(tipo) == 1 and int(qtd) == 15) or (int(tipo) == 3 and int(qtd) == 7):
                numeros, aposta = sorteio_orientado(tipo, qtd, total_linhas=TOTAL_LINHAS_PRECALCULADAS.get(tipo))
                if not numeros:
                    numeros = gerar_numeros_simples(tipo, qtd)
                    bolas_placeholder.markdown("### 🎯 Números sorteados:")
                    st.info("Base de combinações indisponível neste ambiente. Sorteio aleatório aplicado.")
                else:
                    bolas_placeholder.markdown(f"### 🎯 Números sorteados  👉  Combinação  {aposta}")
            else:
                numeros = gerar_numeros_simples(tipo, qtd)
                bolas_placeholder.markdown("### 🎯 Números sorteados:")

            mostrar_bolas_com_imagem(numeros)

            if tipo == 3:
                mes_sorteado = random.randint(1, 12)
                mes_nome = MES[mes_sorteado - 1]
                mes_placeholder.success(f"📅 Mês da Sorte sorteado\n###### :point_right: {mes_nome}")

if secao == opcoes_aba[1]:
    st.subheader("🔍 Consultar resultado de concursos anteriores")

    tipo_hist = st.radio("Tipo de jogo", ["LotoFácil", "MegaSena", "Dia de Sorte"], key="hist_tipo", horizontal=True)
    jogo = {"LotoFácil": 1, "MegaSena": 2, "Dia de Sorte": 3}[tipo_hist]

    chave_ult = f"hist_ultimo_{jogo}"
    chave_erro_ult = f"hist_erro_ult_{jogo}"

    if chave_ult not in st.session_state:
        try:
            st.session_state[chave_ult] = int(obter_resultado_api(jogo, silencioso=False)["numero"])
            st.session_state[chave_erro_ult] = None
        except Exception as e:
            st.session_state[chave_ult] = None
            st.session_state[chave_erro_ult] = f"{type(e).__name__}: {e}"

    ultimo = st.session_state[chave_ult]

    if ultimo is None:
        st.error("Não foi possível obter o último concurso em nenhuma das fontes.")
        st.caption(f"Motivo: {st.session_state[chave_erro_ult]}")
        valor_inicial = 1
        if st.button("🔄 Tentar novamente", key=f"hist_retry_{jogo}"):
            for k in (chave_ult, chave_erro_ult, f"hist_num_{jogo}", "caixa_bloqueada",
                      "hist_dados", "hist_erro_busca"):
                st.session_state.pop(k, None)
            st.rerun()
    else:
        rotulos = {"CAIXA": "portal da CAIXA", "LOTOQUANT": "LOTOQUANT", "loterias-api": "loterias-api"}
        fonte = st.session_state.get("resultado_fonte", "CAIXA")
        st.caption(f"Último concurso disponível: **{ultimo}** — fonte: {rotulos.get(fonte, fonte)}")
        if fonte == "LOTOQUANT":
            st.caption("Dados por [LOTOQUANT](https://lotoquant.com.br)")
        valor_inicial = ultimo

    col1, col2, col3 = st.columns([1, 1, 1])
    with col1:
        num = st.number_input(
            "Número do concurso",
            min_value=1,
            step=1,
            value=int(valor_inicial),
            format="%d",
            key=f"hist_num_{jogo}",
        )

    if st.button("📌 Mostrar resultado do concurso"):
        try:
            st.session_state["hist_dados"] = obter_resultado_api(jogo, str(num), silencioso=False)
            st.session_state["hist_erro_busca"] = None
        except Exception as e:
            st.session_state["hist_dados"] = None
            st.session_state["hist_erro_busca"] = f"{type(e).__name__}: {e}"
        st.session_state["hist_dados_tipo"] = jogo

    erro_busca = st.session_state.get("hist_erro_busca")
    dados = st.session_state.get("hist_dados")

    if erro_busca:
        st.error("A consulta do concurso falhou.")
        st.caption(f"Motivo: {erro_busca}")
    elif dados and st.session_state.get("hist_dados_tipo") == jogo:
        tipo_jogo = dados.get("tipoJogo", "").replace("_", " ").title()
        numero = dados.get("numero", "?")
        data = dados.get("dataApuracao", "?")
        st.info(f"### 🧾 {tipo_jogo} - Concurso {numero} em {data}")

        dezenas = dados.get("listaDezenas", [])
        if dezenas:
            mostrar_bolas_com_imagem(dezenas)
        else:
            st.warning("Números sorteados não disponíveis.")

        if dados.get("tipoJogo") == "DIA_DE_SORTE":
            mes_extenso = nome_mes_extenso(dados.get("nomeTimeCoracaoMesSorte"))
            if mes_extenso:
                st.success(f"📅 Mês da Sorte sorteado\n\n## 🎯 {mes_extenso}")
                
        if dados.get("listaRateioPremio"):
            mostrar_faixas_premiacao(dados["listaRateioPremio"])
        else:
            st.info("Premiação não disponível para esse concurso.")
    elif dados:
        st.info("O resultado guardado é de outro jogo. Clique em Mostrar para consultar este.")