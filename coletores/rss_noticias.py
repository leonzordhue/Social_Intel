"""
coletores/rss_noticias.py
Coleta notícias sobre perfis monitorados via Google News RSS.

Base arquitetural: padrão validado do Observatório de Sinistros SEINFRA/AM
(REFERENCIA_BUSCADOR_SINISTROS_COMPLETA.md) — adaptado para monitoramento
de candidatos e influencers.

AKE - vícios_conhecidos:
  - Vício#1: Sem delay entre requests → bloqueio temporário do Google.
             Solução: time.sleep(2.5) obrigatório entre termos.
  - Vício#2: Dedup por link falha (Google News usa redirect links dinâmicos).
             Solução: dedup por título normalizado.
  - Vício#3: Termos genéricos capturam falsos positivos.
             Solução: usar nome entre aspas + âncoras contextuais.
  - Vício#4: Sem dicionário de apelidos → ~30% de falsos negativos.
             Solução: campo 'apelidos' no config.json alimenta os termos.
"""

import feedparser
import time
import re
import json
from datetime import datetime, timedelta
from typing import List, Dict


class RSSCandidatoCollector:
    """
    Coleta e filtra notícias sobre candidatos/influencers via Google News RSS.
    """

    DELAY_ENTRE_TERMOS = 2.5   # segundos — Lição #1 REFERENCIA_BUSCADOR
    MAX_DIAS_RETROATIVOS = 60

    # Termos que sinalizam conteúdo irrelevante (publicidade, spam)
    _EXCLUSAO = {
        "patrocinado", "publicidade", "sponsored", "anúncio",
        "compre agora", "clique aqui", "oferta", "promoção"
    }

    def __init__(self, dias: int = 30):
        self.dias = min(dias, self.MAX_DIAS_RETROATIVOS)
        self._titulos_vistos: set = set()   # dedup em memória por execução

    # ──────────────────────────────────────────────
    # GERAÇÃO DE TERMOS
    # ──────────────────────────────────────────────

    def gerar_termos(self, perfil: dict) -> List[str]:
        """
        Gera termos de busca para o perfil.
        Padrão: nome exato entre aspas + âncoras contextuais.

        perfil: objeto do array 'perfis' do config.json
        """
        nome = perfil["nome"]
        municipio = perfil.get("municipio_foco", "")
        estado = perfil.get("estado_foco", "Amazonas")
        partido = perfil.get("partido", "")
        apelidos = perfil.get("apelidos", [])

        termos = []

        # Nome completo entre aspas (precisão alta)
        termos.append(f'"{nome}"')
        termos.append(f'"{nome}" candidato')
        termos.append(f'"{nome}" política')
        termos.append(f'"{nome}" eleições')

        if municipio:
            termos.append(f'"{nome}" {municipio}')

        if estado and estado not in municipio:
            termos.append(f'"{nome}" {estado}')

        if partido:
            termos.append(f'"{nome}" {partido}')

        # Apelidos conhecidos — Lição #4 REFERENCIA_BUSCADOR
        for apelido in apelidos:
            if len(apelido) >= 5:   # evitar apelidos muito curtos (ambíguos)
                termos.append(f'"{apelido}"')
                if municipio:
                    termos.append(f'"{apelido}" {municipio}')

        # Remover duplicatas mantendo ordem
        vistos = set()
        termos_unicos = []
        for t in termos:
            if t not in vistos:
                vistos.add(t)
                termos_unicos.append(t)

        return termos_unicos

    # ──────────────────────────────────────────────
    # BUSCA E FILTRAGEM
    # ──────────────────────────────────────────────

    def buscar(self, perfil: dict) -> List[dict]:
        """
        Busca notícias para o perfil e retorna lista filtrada e deduplicada.
        """
        termos = self.gerar_termos(perfil)
        perfil_id = perfil["id"]
        perfil_nome = perfil["nome"]
        corte_data = datetime.now() - timedelta(days=self.dias)

        print(f"    [RSS] {len(termos)} termos para '{perfil_nome}'")

        todas_noticias = []

        for idx, termo in enumerate(termos, 1):
            url = self._build_url(termo)

            try:
                feed = feedparser.parse(url)
                novas = 0

                for entry in feed.entries:
                    noticia = self._processar_entry(entry, perfil_id, perfil_nome, termo)
                    if noticia is None:
                        continue

                    # Filtro de data
                    try:
                        dt_noticia = datetime.strptime(
                            noticia["data_noticia"], "%a, %d %b %Y %H:%M:%S %z"
                        ).replace(tzinfo=None)
                        if dt_noticia < corte_data:
                            continue
                    except (ValueError, TypeError):
                        pass   # data inválida → incluir por precaução

                    todas_noticias.append(noticia)
                    novas += 1

                print(f"    [RSS] Termo {idx}/{len(termos)}: '{termo[:50]}' "
                      f"→ {novas} novas")

            except Exception as e:
                print(f"    [RSS] Erro no termo '{termo[:40]}': {e}")

            time.sleep(self.DELAY_ENTRE_TERMOS)

        print(f"    [RSS] Total coletado para '{perfil_nome}': "
              f"{len(todas_noticias)} notícias")
        return todas_noticias

    def _processar_entry(
        self, entry, perfil_id: str, perfil_nome: str, termo: str
    ) -> Dict | None:
        """
        Converte entry do feedparser em dict normalizado.
        Retorna None se duplicata ou excluído.
        """
        titulo = getattr(entry, "title", "").strip()
        if not titulo:
            return None

        # Dedup por título normalizado — Lição #2 REFERENCIA_BUSCADOR
        titulo_norm = re.sub(r"[^a-záéíóúàãõâêîôûçñ0-9]", "", titulo.lower())
        if titulo_norm in self._titulos_vistos:
            return None
        self._titulos_vistos.add(titulo_norm)

        descricao = re.sub(r"<[^>]+>", "", getattr(entry, "summary", ""))

        # Filtro de exclusão
        texto_lower = f"{titulo} {descricao}".lower()
        if any(p in texto_lower for p in self._EXCLUSAO):
            return None

        fonte = ""
        source = getattr(entry, "source", None)
        if source:
            fonte = getattr(source, "title", "")

        return {
            "perfil_id": perfil_id,
            "perfil_nome": perfil_nome,
            "titulo": titulo,
            "link": getattr(entry, "link", ""),
            "fonte": fonte,
            "data_noticia": getattr(entry, "published", ""),
            "descricao": descricao[:800],
            "termo_busca": termo,
            "data_coleta": datetime.now().isoformat(),
            "sentimento": None,      # preenchido pela camada de IA
            "score_sentimento": None,
            "resumo_ia": None,
            "municipio_mencionado": self._extrair_municipio(titulo + " " + descricao)
        }

    @staticmethod
    def _build_url(termo: str) -> str:
        encoded = termo.replace(" ", "+").replace('"', '%22')
        return (
            f"https://news.google.com/rss/search?"
            f"q={encoded}&hl=pt-BR&gl=BR&ceid=BR:pt"
        )

    # ──────────────────────────────────────────────
    # EXTRAÇÃO GEOGRÁFICA
    # ──────────────────────────────────────────────

    # Lista básica de municípios do Amazonas (expandir conforme necessidade)
    _MUNICIPIOS_AM = [
        "Manaus", "Parintins", "Itacoatiara", "Manacapuru", "Coari",
        "Tefé", "Maués", "Humaitá", "Manicoré", "Lábrea",
        "Boca do Acre", "Tapauá", "Novo Aripuanã", "Careiro",
        "Iranduba", "Rio Preto da Eva", "Presidente Figueiredo",
        "Autazes", "Barcelos", "São Gabriel da Cachoeira",
        "Tabatinga", "Eirunepé", "Jutaí", "Guajará",
        "Benjamin Constant", "Tonantins", "Fonte Boa"
    ]

    def _extrair_municipio(self, texto: str) -> str:
        """
        Identifica menção de município no texto.
        Testa nomes mais longos primeiro — Lição #12 REFERENCIA_BUSCADOR.
        """
        texto_lower = texto.lower()
        municipios_ordenados = sorted(
            self._MUNICIPIOS_AM, key=len, reverse=True
        )
        for mun in municipios_ordenados:
            if mun.lower() in texto_lower:
                return mun
        return ""

    # ──────────────────────────────────────────────
    # HISTÓRICO LOCAL (CACHE)
    # ──────────────────────────────────────────────

    @staticmethod
    def carregar_historico(path: str = "historico_noticias.json") -> dict:
        """Carrega títulos já processados para dedup persistente entre execuções."""
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}

    @staticmethod
    def salvar_historico(historico: dict, novas: List[dict],
                         path: str = "historico_noticias.json"):
        """Adiciona novas notícias ao histórico local (append-only — Lei 1 AKE)."""
        for n in novas:
            chave = re.sub(r"[^a-z0-9]", "", n["titulo"].lower())
            if chave not in historico:
                historico[chave] = {
                    "titulo": n["titulo"],
                    "data": n["data_noticia"],
                    "link": n["link"]
                }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(historico, f, ensure_ascii=False, indent=2)

    def filtrar_ja_processadas(
        self, noticias: List[dict], historico: dict
    ) -> List[dict]:
        """Remove notícias cujo título já consta no histórico."""
        novas = []
        for n in noticias:
            chave = re.sub(r"[^a-z0-9]", "", n["titulo"].lower())
            if chave not in historico:
                novas.append(n)
        print(f"    [RSS] Após filtro histórico: {len(novas)} novas "
              f"(de {len(noticias)} coletadas)")
        return novas
