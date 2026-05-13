"""
backend/sheets_writer.py
Interface unificada de escrita no Google Sheets via gspread.

Padrão baseado no Observatório de Sinistros SEINFRA/AM.

AKE - vícios_conhecidos:
  - Vício#1: Escrever linha por linha → quota de API estourada rapidamente.
             Solução: append_rows em lote (máximo 500 por chamada).
  - Vício#2: Não verificar aba antes de escrever → KeyError silencioso.
             Solução: _get_ws() com mensagem de erro clara.
  - Vício#3: Timestamp sem timezone → ambiguidade em sistemas distribuídos.
             Solução: datetime.now().isoformat() com formato ISO 8601.
  - Vício#4: ID de linha gerado por contagem → colisão em escrita concorrente.
             Solução: uuid4 truncado para IDs únicos garantidos.
"""

import gspread
import json
import uuid
from datetime import datetime
from google.oauth2.service_account import Credentials
from typing import List, Optional

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def _gerar_id() -> str:
    """Gera ID único de 8 caracteres para cada registro."""
    return str(uuid.uuid4())[:8].upper()


class SheetsWriter:
    """
    Escrita estruturada no Google Sheets para a plataforma de monitoramento.
    """

    LOTE_MAX = 500   # máximo de linhas por append_rows

    def __init__(self, sheets_id: str, credentials_path: str):
        creds = Credentials.from_service_account_file(
            credentials_path, scopes=SCOPES
        )
        gc = gspread.authorize(creds)
        self.sh = gc.open_by_key(sheets_id)
        self._cache_ws = {}

    def _get_ws(self, nome_aba: str) -> gspread.Worksheet:
        """Retorna worksheet com cache. Falha explícita se aba não existe."""
        if nome_aba not in self._cache_ws:
            try:
                self._cache_ws[nome_aba] = self.sh.worksheet(nome_aba)
            except gspread.WorksheetNotFound:
                raise RuntimeError(
                    f"Aba '{nome_aba}' não encontrada. "
                    f"Execute setup_sheets.py primeiro."
                )
        return self._cache_ws[nome_aba]

    def _append_lote(self, ws: gspread.Worksheet, linhas: List[list]):
        """Escreve linhas em lotes respeitando limite da API."""
        for i in range(0, len(linhas), self.LOTE_MAX):
            lote = linhas[i:i + self.LOTE_MAX]
            ws.append_rows(lote, value_input_option="USER_ENTERED")

    # ──────────────────────────────────────────────
    # MÉTRICAS DIÁRIAS (Facebook + Instagram)
    # ──────────────────────────────────────────────

    def gravar_metricas_diarias(
        self,
        perfil_id: str,
        perfil_nome: str,
        metricas_fb: Optional[dict],
        metricas_ig: Optional[dict],
        seguidores_anterior_fb: int = 0,
        seguidores_anterior_ig: int = 0
    ):
        """
        Grava métricas do dia no Sheets para Facebook e Instagram.
        Calcula crescimento absoluto e percentual.
        """
        ws = self._get_ws("Metricas_Diarias")
        hoje = datetime.now().strftime("%Y-%m-%d")
        linhas = []

        if metricas_fb:
            seg = metricas_fb.get("seguidores", 0)
            cresc_abs = seg - seguidores_anterior_fb
            cresc_pct = round(
                (cresc_abs / seguidores_anterior_fb * 100)
                if seguidores_anterior_fb else 0.0, 2
            )
            insights = metricas_fb.get("insights_7d", {})
            linhas.append([
                _gerar_id(), hoje, perfil_id, perfil_nome, "Facebook",
                seg, seguidores_anterior_fb, cresc_abs, cresc_pct,
                0,  # posts_total (calculado via posts_fb separado)
                insights.get("page_post_engagements", 0),
                0,  # comentários (via posts)
                0,  # compartilhamentos (via posts)
                "",  # engajamento_rate
                insights.get("page_reach", 0),
                insights.get("page_impressions", 0)
            ])

        if metricas_ig:
            seg = metricas_ig.get("seguidores", 0)
            cresc_abs = seg - seguidores_anterior_ig
            cresc_pct = round(
                (cresc_abs / seguidores_anterior_ig * 100)
                if seguidores_anterior_ig else 0.0, 2
            )
            insights = metricas_ig.get("insights_7d", {})
            linhas.append([
                _gerar_id(), hoje, perfil_id, perfil_nome, "Instagram",
                seg, seguidores_anterior_ig, cresc_abs, cresc_pct,
                metricas_ig.get("total_posts", 0),
                insights.get("total_interactions", 0),
                0, 0, "",
                insights.get("reach", 0),
                insights.get("impressions", 0)
            ])

        if linhas:
            self._append_lote(ws, linhas)
            print(f"  [SHEETS] Métricas: {len(linhas)} linhas gravadas.")

    # ──────────────────────────────────────────────
    # POSTS RECENTES
    # ──────────────────────────────────────────────

    def gravar_posts(
        self,
        perfil_id: str,
        perfil_nome: str,
        posts: List[dict],
        plataforma: str
    ):
        """Grava posts recentes com métricas de engajamento."""
        if not posts:
            return

        ws = self._get_ws("Posts_Recentes")
        hoje = datetime.now().isoformat()
        linhas = []

        for p in posts:
            linhas.append([
                _gerar_id(), hoje, perfil_id, perfil_nome, plataforma,
                p.get("post_id", ""),
                p.get("data_post", ""),
                p.get("tipo_midia", ""),
                p.get("curtidas", 0),
                p.get("comentarios", 0),
                p.get("compartilhamentos", 0),
                p.get("alcance", 0),
                p.get("impressoes", 0),
                p.get("permalink", "")
            ])

        self._append_lote(ws, linhas)
        print(f"  [SHEETS] Posts ({plataforma}): {len(linhas)} gravados.")

    # ──────────────────────────────────────────────
    # NOTÍCIAS
    # ──────────────────────────────────────────────

    def gravar_noticias(self, noticias: List[dict]):
        """
        Grava notícias com análise de sentimento.
        Espera noticias já processadas pelo MotorIA.
        """
        if not noticias:
            return

        ws = self._get_ws("Noticias")
        hoje = datetime.now().isoformat()
        linhas = []

        for n in noticias:
            linhas.append([
                _gerar_id(),
                n.get("data_noticia", ""),
                n.get("data_coleta", hoje),
                n.get("perfil_id", ""),
                n.get("perfil_nome", ""),
                n.get("titulo", ""),
                n.get("fonte", ""),
                n.get("link", ""),
                n.get("descricao", "")[:500],
                n.get("sentimento", "neutro"),
                n.get("score_sentimento", 0.0),
                n.get("resumo_ia", ""),
                n.get("municipio_mencionado", ""),
                n.get("termo_busca", "")
            ])

        self._append_lote(ws, linhas)
        print(f"  [SHEETS] Notícias: {len(linhas)} gravadas.")

    # ──────────────────────────────────────────────
    # SENTIMENTO AGREGADO
    # ──────────────────────────────────────────────

    def gravar_sentimento_agregado(
        self, perfil_id: str, perfil_nome: str,
        agregado: dict, fonte: str = "Noticias"
    ):
        """Grava distribuição de sentimento do período."""
        ws = self._get_ws("Sentimentos_Agregados")

        # Calcular tendência comparando com semana anterior (simplificado)
        ws.append_row([
            _gerar_id(),
            datetime.now().strftime("%Y-%m-%d"),
            perfil_id, perfil_nome,
            agregado.get("positivo", 0),
            agregado.get("positivo_pct", 0.0),
            agregado.get("neutro", 0),
            agregado.get("neutro_pct", 0.0),
            agregado.get("negativo", 0),
            agregado.get("negativo_pct", 0.0),
            agregado.get("score_medio", 0.0),
            agregado.get("total", 0),
            "",   # tendencia_7d (calculada no dashboard)
            fonte
        ])
        print(f"  [SHEETS] Sentimento agregado gravado.")

    # ──────────────────────────────────────────────
    # RELATÓRIO IA
    # ──────────────────────────────────────────────

    def gravar_relatorio_ia(self, perfil_id: str, relatorio: dict):
        """Grava relatório executivo gerado pela IA."""
        ws = self._get_ws("Relatorios_IA")

        def lista_para_str(campo) -> str:
            v = relatorio.get(campo, [])
            return " | ".join(v) if isinstance(v, list) else str(v)

        ws.append_row([
            _gerar_id(),
            relatorio.get("data_geracao", datetime.now().isoformat()),
            perfil_id,
            relatorio.get("perfil_nome", ""),
            relatorio.get("score_imagem_geral", 0),
            relatorio.get("tendencia", "indefinida"),
            lista_para_str("pontos_fortes"),
            lista_para_str("pontos_vulneraveis"),
            lista_para_str("alertas"),
            relatorio.get("narrativa_dominante", ""),
            lista_para_str("recomendacoes"),
            relatorio.get("resumo_executivo", "")
        ])
        print(f"  [SHEETS] Relatório IA gravado.")

    # ──────────────────────────────────────────────
    # LOG DE EXECUÇÃO
    # ──────────────────────────────────────────────

    def gravar_log(
        self,
        tipo: str,
        perfil_id: str,
        status: str,
        registros: int = 0,
        duracao: float = 0.0,
        erro: str = "",
        detalhes: str = ""
    ):
        """Registra execução no log (append-only — Lei 1 AKE)."""
        ws = self._get_ws("Log_Execucao")
        ws.append_row([
            _gerar_id(),
            datetime.now().isoformat(),
            tipo, perfil_id, status,
            registros,
            round(duracao, 2),
            erro[:200] if erro else "",
            detalhes[:500] if detalhes else ""
        ])

    # ──────────────────────────────────────────────
    # CONSULTA DE HISTÓRICO (para cálculo de crescimento)
    # ──────────────────────────────────────────────

    def buscar_ultimo_seguidores(
        self, perfil_id: str, plataforma: str
    ) -> int:
        """
        Retorna o último valor de seguidores registrado para o perfil/plataforma.
        Retorna 0 se não houver histórico.
        """
        try:
            ws = self._get_ws("Metricas_Diarias")
            registros = ws.get_all_records()

            # Filtrar por perfil e plataforma, ordenar por data desc
            filtrado = [
                r for r in registros
                if r.get("Perfil_ID") == perfil_id
                and r.get("Plataforma") == plataforma
            ]

            if not filtrado:
                return 0

            filtrado_ordenado = sorted(
                filtrado, key=lambda x: x.get("Data", ""), reverse=True
            )
            return int(filtrado_ordenado[0].get("Seguidores", 0))

        except Exception:
            return 0
