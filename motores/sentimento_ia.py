"""
motores/sentimento_ia.py
Motor de análise de sentimento baseado em palavras-chave em português.
Versão sem dependência de API de IA — funciona 100% offline.
"""

import re
from datetime import datetime
from typing import List, Optional

# ── Dicionário de palavras positivas
PALAVRAS_POSITIVAS = {
    "aprovação", "aprovado", "aprovada", "inaugurou", "inauguração",
    "entregou", "entrega", "benefício", "benefícios", "vitória",
    "sucesso", "conquista", "avanço", "melhoria", "investimento",
    "obra", "realização", "celebração", "homenagem", "reconhecimento",
    "eleito", "eleita", "apoio", "parceria", "acordo", "projeto",
    "progresso", "desenvolvimento", "crescimento", "resultado",
    "positivo", "positiva", "excelente", "ótimo", "boa", "bom",
    "ganhou", "venceu", "liderou", "liderança", "destaque",
    "elogios", "elogiado", "parabenizado", "homenageado",
    "inaugurou", "entregou", "viabilizou", "garantiu", "assegurou",
    "ampliou", "expandiu", "fortaleceu", "melhorou", "resolveu"
}

# ── Dicionário de palavras negativas
PALAVRAS_NEGATIVAS = {
    "denúncia", "denunciado", "denunciada", "investigado", "investigada",
    "escândalo", "corrupção", "fraude", "desvio", "superfaturamento",
    "crise", "problema", "falha", "erro", "crítica", "criticado",
    "acusado", "acusação", "processo", "ação judicial", "inquérito",
    "prisão", "preso", "detido", "condenado", "condenação",
    "polêmica", "polêmico", "controverso", "contestado", "rejeitado",
    "derrotado", "perdeu", "caiu", "queda", "declínio", "retrocesso",
    "abandono", "descaso", "negligência", "omissão", "irregularidade",
    "irregularidades", "suspeito", "suspeita", "ilegal", "ilícito",
    "protesto", "manifestação contra", "repúdio", "indignação",
    "violência", "conflito", "impasse", "paralisação", "greve"
}


class MotorIA:
    """
    Analisador de sentimento por palavras-chave — sem API externa.
    Interface idêntica à versão com Claude API para compatibilidade total.
    """

    def analisar_sentimentos(self, noticias: List[dict]) -> List[dict]:
        """
        Analisa sentimento de lista de notícias.
        Retorna a mesma lista com sentimento, score e resumo preenchidos.
        """
        if not noticias:
            return noticias

        print(f"  [SENTIMENTO] Analisando {len(noticias)} notícias por palavras-chave...")
        resultado = list(noticias)

        for n in resultado:
            texto = f"{n.get('titulo', '')} {n.get('descricao', '')}".lower()
            sentimento, score = self._classificar(texto)
            n["sentimento"]       = sentimento
            n["score_sentimento"] = score
            n["resumo_ia"]        = self._gerar_resumo(sentimento, n.get("titulo", ""))

        pos = sum(1 for n in resultado if n["sentimento"] == "positivo")
        neu = sum(1 for n in resultado if n["sentimento"] == "neutro")
        neg = sum(1 for n in resultado if n["sentimento"] == "negativo")
        print(f"  [SENTIMENTO] Resultado: {pos} positivos / {neu} neutros / {neg} negativos")

        return resultado

    def _classificar(self, texto: str):
        """
        Conta ocorrências de palavras positivas e negativas no texto.
        Retorna (sentimento, score).
        """
        texto_limpo = re.sub(r"[^a-záéíóúàãõâêîôûçñ\s]", " ", texto)
        palavras = set(texto_limpo.split())

        pontos_pos = len(palavras & PALAVRAS_POSITIVAS)
        pontos_neg = len(palavras & PALAVRAS_NEGATIVAS)

        if pontos_pos == 0 and pontos_neg == 0:
            return "neutro", 0.0

        total = pontos_pos + pontos_neg
        score = round((pontos_pos - pontos_neg) / total, 2)

        if score > 0.1:
            return "positivo", score
        elif score < -0.1:
            return "negativo", score
        else:
            return "neutro", score

    def _gerar_resumo(self, sentimento: str, titulo: str) -> str:
        mapa = {
            "positivo": "Cobertura com tom favorável ao perfil monitorado.",
            "negativo": "Cobertura com tom crítico ou desfavorável.",
            "neutro":   "Cobertura de caráter informativo sem tom definido."
        }
        return mapa.get(sentimento, "")

    def gerar_relatorio_imagem(
        self,
        perfil_nome: str,
        metricas_fb: Optional[dict],
        metricas_ig: Optional[dict],
        noticias_analisadas: List[dict],
        historico_seguidores: List[dict]
    ) -> dict:
        """
        Gera relatório executivo baseado nos dados coletados — sem IA.
        Usa regras e métricas para calcular score e tendência.
        """
        total = len(noticias_analisadas) or 1
        pos   = sum(1 for n in noticias_analisadas if n.get("sentimento") == "positivo")
        neg   = sum(1 for n in noticias_analisadas if n.get("sentimento") == "negativo")
        neu   = sum(1 for n in noticias_analisadas if n.get("sentimento") == "neutro")

        pos_pct = round(pos / total * 100, 1)
        neg_pct = round(neg / total * 100, 1)

        # Score base: proporção de notícias positivas vs negativas (0-100)
        score_sentimento = round(50 + (pos - neg) / total * 50)
        score_sentimento = max(0, min(100, score_sentimento))

        # Bonus por seguidores disponíveis
        tem_fb = metricas_fb is not None
        tem_ig = metricas_ig is not None
        score_final = score_sentimento

        # Tendência por negativos vs positivos
        if pos_pct > 50:
            tendencia = "crescendo"
        elif neg_pct > 40:
            tendencia = "decrescendo"
        else:
            tendencia = "estável"

        # Pontos fortes automáticos
        fortes = []
        if pos_pct >= 40:
            fortes.append(f"{pos_pct}% das notícias com cobertura positiva")
        if tem_fb and metricas_fb.get("seguidores", 0) > 0:
            fortes.append(f"Presença ativa no Facebook ({metricas_fb['seguidores']:,} seguidores)")
        if tem_ig and metricas_ig.get("seguidores", 0) > 0:
            fortes.append(f"Presença ativa no Instagram ({metricas_ig['seguidores']:,} seguidores)")
        if total >= 10:
            fortes.append(f"Alto volume de cobertura: {total} notícias no período")
        if not fortes:
            fortes.append("Perfil com presença registrada na mídia digital")

        # Vulnerabilidades automáticas
        vulns = []
        if neg_pct >= 30:
            vulns.append(f"{neg_pct}% das notícias com tom negativo — atenção à narrativa")
        if neg_pct >= 50:
            vulns.append("Cobertura predominantemente negativa — requer ação de comunicação")
        if not tem_fb and not tem_ig:
            vulns.append("Dados de redes sociais indisponíveis — verificar configuração")
        if total < 5:
            vulns.append("Baixo volume de cobertura — perfil com pouca visibilidade na mídia")
        if not vulns:
            vulns.append("Nenhuma vulnerabilidade crítica identificada no período")

        # Resumo executivo
        resumo = (
            f"{perfil_nome} apresenta score de imagem {score_final}/100 no período analisado, "
            f"com {total} notícias coletadas ({pos_pct}% positivas, {neg_pct}% negativas). "
            f"Tendência classificada como '{tendencia}' com base na distribuição de sentimento."
        )

        return {
            "perfil_nome":        perfil_nome,
            "score_imagem_geral": score_final,
            "tendencia":          tendencia,
            "narrativa_dominante": "Cobertura predominantemente positiva" if pos >= neg
                                   else "Cobertura com pontos críticos" if neg > pos
                                   else "Cobertura equilibrada",
            "pontos_fortes":      fortes,
            "pontos_vulneraveis": vulns,
            "alertas":            [f"Volume negativo elevado ({neg_pct}%)"] if neg_pct >= 50 else [],
            "recomendacoes":      [
                "Manter produção de conteúdo positivo nas redes sociais",
                "Monitorar fontes com maior frequência de cobertura negativa",
                "Engajar com veículos que geraram cobertura positiva"
            ],
            "resumo_executivo":   resumo,
            "data_geracao":       datetime.now().isoformat()
        }

    @staticmethod
    def calcular_sentimento_agregado(noticias: List[dict]) -> dict:
        total = len(noticias)
        if total == 0:
            return {
                "total": 0, "positivo": 0, "neutro": 0, "negativo": 0,
                "positivo_pct": 0.0, "neutro_pct": 0.0, "negativo_pct": 0.0,
                "score_medio": 0.0
            }
        pos = sum(1 for n in noticias if n.get("sentimento") == "positivo")
        neu = sum(1 for n in noticias if n.get("sentimento") == "neutro")
        neg = sum(1 for n in noticias if n.get("sentimento") == "negativo")
        scores = [n.get("score_sentimento", 0.0) for n in noticias
                  if n.get("score_sentimento") is not None]
        score_medio = round(sum(scores) / len(scores), 3) if scores else 0.0
        return {
            "total": total,
            "positivo": pos, "neutro": neu, "negativo": neg,
            "positivo_pct": round(pos / total * 100, 1),
            "neutro_pct":   round(neu / total * 100, 1),
            "negativo_pct": round(neg / total * 100, 1),
            "score_medio":  score_medio
        }