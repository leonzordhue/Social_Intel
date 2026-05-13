"""
coletores/meta_api.py
Coletor oficial via Meta Graph API v21.0

Cobertura:
  - Facebook Pages: seguidores, curtidas, engagement, posts recentes
  - Instagram Business/Creator: seguidores, mídia, insights

Requisitos de permissão do App Meta:
  pages_read_engagement
  pages_show_list
  instagram_basic
  instagram_manage_insights
  read_insights

AKE - vícios_conhecidos:
  - Vício#1: User Token expira em 2h. NUNCA usar para automação.
              Usar Page Access Token de longa duração ou System User Token.
  - Vício#2: Insights de Instagram só funcionam em contas Business ou Creator.
              Contas pessoais retornam 403. Tratar no fallback.
  - Vício#3: Rate limit de 200 calls/hora para insights. Não fazer loop sem sleep.
  - Vício#4: Campo 'engagement' em Pages é deprecated na v21+. Usar
              page_engaged_users via insights.
"""

import requests
import time
import json
from datetime import datetime, timedelta
from typing import Optional


class MetaAPICollector:
    """
    Interface com Meta Graph API para coleta de métricas de páginas públicas.
    """

    BASE = "https://graph.facebook.com/v21.0"
    DELAY_ENTRE_CALLS = 1.5  # segundos — respeitar rate limit

    def __init__(self, access_token: str):
        self.token = access_token

    # ──────────────────────────────────────────────
    # MÉTODO INTERNO
    # ──────────────────────────────────────────────

    def _get(self, endpoint: str, params: dict, tentativa: int = 1) -> dict:
        """
        GET com retry automático (até 3 tentativas) e tratamento de rate limit.
        """
        params["access_token"] = self.token
        url = f"{self.BASE}/{endpoint}"

        try:
            r = requests.get(url, params=params, timeout=30)
            data = r.json()

            if "error" in data:
                code = data["error"].get("code", 0)
                msg = data["error"].get("message", "")

                # Rate limit (código 4 ou 17)
                if code in (4, 17) and tentativa <= 3:
                    print(f"  [META] Rate limit. Aguardando 60s (tentativa {tentativa})...")
                    time.sleep(60)
                    return self._get(endpoint, params, tentativa + 1)

                raise RuntimeError(f"Meta API Error {code}: {msg}")

            return data

        except requests.RequestException as e:
            if tentativa <= 3:
                print(f"  [META] Erro de rede. Retry {tentativa}/3...")
                time.sleep(10 * tentativa)
                return self._get(endpoint, params, tentativa + 1)
            raise RuntimeError(f"Falha de rede após 3 tentativas: {e}")

    # ──────────────────────────────────────────────
    # FACEBOOK PAGE
    # ──────────────────────────────────────────────

    def get_page_metrics(self, page_id: str) -> dict:
        """
        Retorna métricas básicas da página do Facebook.
        page_id: ID numérico ou username da página.
        """
        data = self._get(page_id, {
            "fields": "id,name,username,fan_count,followers_count,category"
        })

        time.sleep(self.DELAY_ENTRE_CALLS)

        # Tentar buscar insights de engajamento (7 dias)
        insights = self._get_page_insights(page_id)

        return {
            "plataforma": "facebook",
            "page_id": data.get("id"),
            "nome": data.get("name"),
            "username": data.get("username"),
            "seguidores": data.get("followers_count", 0),
            "curtidas_pagina": data.get("fan_count", 0),
            "categoria": data.get("category"),
            "insights_7d": insights,
            "coletado_em": datetime.now().isoformat()
        }

    def _get_page_insights(self, page_id: str) -> dict:
        """
        Busca insights de engajamento da página (7 dias).
        Retorna dict vazio em caso de permissão insuficiente.
        """
        try:
            data = self._get(f"{page_id}/insights", {
                "metric": "page_post_engagements,page_impressions,page_reach",
                "period": "week",
                "date_preset": "last_7d"
            })
            time.sleep(self.DELAY_ENTRE_CALLS)

            resultado = {}
            for item in data.get("data", []):
                nome = item.get("name")
                valores = item.get("values", [])
                if valores:
                    resultado[nome] = valores[-1].get("value", 0)
            return resultado

        except RuntimeError as e:
            print(f"  [META] Insights indisponíveis para a page: {e}")
            return {}

    def get_page_posts(self, page_id: str, limite: int = 10) -> list:
        """
        Retorna posts recentes da página com métricas de engajamento.
        """
        data = self._get(f"{page_id}/posts", {
            "fields": "id,created_time,message,story,reactions.summary(true),"
                      "comments.summary(true),shares,full_picture,permalink_url",
            "limit": limite
        })
        time.sleep(self.DELAY_ENTRE_CALLS)

        posts = []
        for post in data.get("data", []):
            posts.append({
                "post_id": post.get("id"),
                "data_post": post.get("created_time"),
                "mensagem": (post.get("message") or post.get("story") or "")[:500],
                "curtidas": post.get("reactions", {}).get("summary", {}).get("total_count", 0),
                "comentarios": post.get("comments", {}).get("summary", {}).get("total_count", 0),
                "compartilhamentos": post.get("shares", {}).get("count", 0),
                "permalink": post.get("permalink_url"),
                "tipo_midia": "imagem" if post.get("full_picture") else "texto"
            })

        return posts

    # ──────────────────────────────────────────────
    # INSTAGRAM BUSINESS / CREATOR
    # ──────────────────────────────────────────────

    def get_ig_business_id(self, page_id: str) -> Optional[str]:
        """
        Obtém o ID da conta Instagram Business vinculada à página do Facebook.
        Pré-requisito: a página deve estar vinculada a uma conta IG Business.
        """
        try:
            data = self._get(page_id, {
                "fields": "instagram_business_account"
            })
            time.sleep(self.DELAY_ENTRE_CALLS)
            ig_account = data.get("instagram_business_account", {})
            return ig_account.get("id")
        except RuntimeError:
            return None

    def get_ig_metrics(self, ig_user_id: str) -> dict:
        """
        Retorna métricas do perfil Instagram Business/Creator.
        ig_user_id: ID numérico da conta IG Business.
        """
        data = self._get(ig_user_id, {
            "fields": "id,username,name,biography,followers_count,"
                      "follows_count,media_count,profile_picture_url,website"
        })
        time.sleep(self.DELAY_ENTRE_CALLS)

        # Insights do perfil (últimos 7 dias)
        insights = self._get_ig_insights(ig_user_id)

        return {
            "plataforma": "instagram",
            "ig_user_id": data.get("id"),
            "username": data.get("username"),
            "nome": data.get("name"),
            "biografia": data.get("biography", ""),
            "seguidores": data.get("followers_count", 0),
            "seguindo": data.get("follows_count", 0),
            "total_posts": data.get("media_count", 0),
            "website": data.get("website"),
            "insights_7d": insights,
            "coletado_em": datetime.now().isoformat()
        }

    def _get_ig_insights(self, ig_user_id: str) -> dict:
        """
        Insights de conta IG Business: alcance, impressões, visualizações de perfil.
        """
        try:
            metricas = ["reach", "impressions", "profile_views",
                        "accounts_engaged", "total_interactions"]

            data = self._get(f"{ig_user_id}/insights", {
                "metric": ",".join(metricas),
                "period": "day",
                "metric_type": "total_value",
                "since": int((datetime.now() - timedelta(days=7)).timestamp()),
                "until": int(datetime.now().timestamp())
            })
            time.sleep(self.DELAY_ENTRE_CALLS)

            resultado = {}
            for item in data.get("data", []):
                resultado[item.get("name")] = item.get("total_value", {}).get("value", 0)

            return resultado

        except RuntimeError as e:
            print(f"  [META] IG Insights indisponíveis: {e}")
            return {}

    def get_ig_posts(self, ig_user_id: str, limite: int = 10) -> list:
        """
        Retorna posts recentes do Instagram Business com métricas.
        """
        data = self._get(f"{ig_user_id}/media", {
            "fields": "id,timestamp,media_type,like_count,comments_count,"
                      "permalink,thumbnail_url,media_url",
            "limit": limite
        })
        time.sleep(self.DELAY_ENTRE_CALLS)

        posts = []
        for post in data.get("data", []):
            # Buscar insights individuais do post
            insights_post = self._get_ig_post_insights(post.get("id"))

            posts.append({
                "post_id": post.get("id"),
                "data_post": post.get("timestamp"),
                "tipo_midia": post.get("media_type", "").lower(),
                "curtidas": post.get("like_count", 0),
                "comentarios": post.get("comments_count", 0),
                "alcance": insights_post.get("reach", 0),
                "impressoes": insights_post.get("impressions", 0),
                "permalink": post.get("permalink")
            })

        return posts

    def _get_ig_post_insights(self, media_id: str) -> dict:
        """
        Insights de um post específico do Instagram.
        """
        try:
            data = self._get(f"{media_id}/insights", {
                "metric": "reach,impressions,engagement,saved"
            })
            time.sleep(0.5)
            resultado = {}
            for item in data.get("data", []):
                resultado[item.get("name")] = item.get("values", [{}])[0].get("value", 0)
            return resultado
        except RuntimeError:
            return {}

    # ──────────────────────────────────────────────
    # MÉTODO UNIFICADO DE COLETA
    # ──────────────────────────────────────────────

    def coletar_perfil_completo(self, perfil_cfg: dict) -> dict:
        """
        Coleta todas as métricas disponíveis para um perfil configurado.
        Retorna dict unificado com dados de FB e/ou IG.

        perfil_cfg: objeto do array 'perfis' do config.json
        """
        resultado = {
            "perfil_id": perfil_cfg["id"],
            "perfil_nome": perfil_cfg["nome"],
            "facebook": None,
            "instagram": None,
            "posts_fb": [],
            "posts_ig": [],
            "erros": []
        }

        # ── Facebook
        fb_page_id = perfil_cfg.get("facebook", {}).get("page_id")
        if fb_page_id:
            try:
                print(f"    [FB] Coletando página: {fb_page_id}")
                resultado["facebook"] = self.get_page_metrics(fb_page_id)
                resultado["posts_fb"] = self.get_page_posts(fb_page_id)
                print(f"    [FB] OK — {resultado['facebook']['seguidores']} seguidores")
            except RuntimeError as e:
                resultado["erros"].append(f"FB: {e}")
                print(f"    [FB] ERRO: {e}")

        # ── Instagram
        ig_username = perfil_cfg.get("instagram", {}).get("username")
        ig_tipo = perfil_cfg.get("instagram", {}).get("tipo", "personal")

        if ig_username and ig_tipo in ("business", "creator"):
            # Tentar obter IG Business ID via Facebook Page
            ig_business_id = perfil_cfg.get("instagram", {}).get("business_account_id")

            if not ig_business_id and fb_page_id:
                print(f"    [IG] Buscando Business ID via página FB...")
                ig_business_id = self.get_ig_business_id(fb_page_id)

            if ig_business_id:
                try:
                    print(f"    [IG] Coletando conta Business: {ig_business_id}")
                    resultado["instagram"] = self.get_ig_metrics(ig_business_id)
                    resultado["posts_ig"] = self.get_ig_posts(ig_business_id)
                    print(f"    [IG] OK — {resultado['instagram']['seguidores']} seguidores")
                except RuntimeError as e:
                    resultado["erros"].append(f"IG Business: {e}")
                    print(f"    [IG] ERRO: {e}")
            else:
                resultado["erros"].append(
                    "IG: Business ID não encontrado. "
                    "Vincule a página FB à conta IG no Business Manager."
                )
                print(f"    [IG] Business ID não encontrado.")

        elif ig_username and ig_tipo == "personal":
            print(f"    [IG] Conta pessoal '{ig_username}': "
                  "Graph API não cobre. Coleta via RSS apenas.")

        return resultado
