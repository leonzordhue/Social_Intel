"""
main.py — Orquestrador AKE: FETCH → DECODE → EXECUTE → WRITEBACK

Executa o ciclo completo de coleta, análise e gravação para todos
os perfis configurados no config.json.

Uso:
  python main.py              → executa uma vez e agenda
  python main.py --agora      → executa apenas uma vez e sai
  python main.py --perfil ID  → executa somente para um perfil específico
"""

import json
import sys
import time
import argparse
from datetime import datetime
import schedule

# Importações das camadas da plataforma
sys.path.insert(0, ".")
from coletores.meta_api import MetaAPICollector
from coletores.rss_noticias import RSSCandidatoCollector
from motores.sentimento_ia import MotorIA
from backend.sheets_writer import SheetsWriter


# ──────────────────────────────────────────────────────────────────
# CARREGAMENTO DE CONFIGURAÇÃO
# ──────────────────────────────────────────────────────────────────

def carregar_config(path: str = "config.json") -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        raise SystemExit(
            "[ERRO FATAL] config.json não encontrado. "
            "Copie config_template.json para config.json e preencha os dados."
        )


# ──────────────────────────────────────────────────────────────────
# CICLO PRINCIPAL
# ──────────────────────────────────────────────────────────────────

def ciclo_completo(config: dict, perfil_id_filtro: str = None):
    """
    FETCH → DECODE → EXECUTE → WRITEBACK para todos os perfis ativos.
    perfil_id_filtro: se informado, processa apenas o perfil com esse ID.
    """
    inicio = datetime.now()
    print(f"\n{'='*60}")
    print(f"[AKE-CICLO] Início: {inicio.strftime('%d/%m/%Y %H:%M:%S')}")
    print(f"{'='*60}")

    # Inicializar componentes
    meta = MetaAPICollector(config["meta_access_token"])
    rss = RSSCandidatoCollector(dias=config["coleta"]["noticias_dias_retroativos"])
    ia = MotorIA()
    sheets = SheetsWriter(
        sheets_id=config["google_sheets_id"],
        credentials_path=config["google_credentials_path"]
    )

    # Carregar histórico RSS local
    historico_rss = RSSCandidatoCollector.carregar_historico()

    perfis_ativos = [
        p for p in config["perfis"]
        if p.get("ativo", True) and
        (perfil_id_filtro is None or p["id"] == perfil_id_filtro)
    ]

    print(f"[AKE] {len(perfis_ativos)} perfil(is) a processar.\n")

    for perfil in perfis_ativos:
        t_perfil = time.time()
        nome = perfil["nome"]
        pid = perfil["id"]
        erros_perfil = []

        print(f"[FETCH] ─── {nome} ({pid}) ───")

        # ──────────────────────────────────────────────
        # FETCH 1: Meta API (Facebook + Instagram)
        # ──────────────────────────────────────────────
        print(f"  [FETCH-META] Coletando dados das redes sociais...")
        try:
            dados_meta = meta.coletar_perfil_completo(perfil)
        except Exception as e:
            erros_perfil.append(f"Meta API: {e}")
            dados_meta = {
                "perfil_id": pid, "perfil_nome": nome,
                "facebook": None, "instagram": None,
                "posts_fb": [], "posts_ig": [], "erros": [str(e)]
            }
            print(f"  [FETCH-META] ERRO: {e}")

        # ──────────────────────────────────────────────
        # FETCH 2: RSS (Notícias)
        # ──────────────────────────────────────────────
        print(f"  [FETCH-RSS] Coletando notícias...")
        try:
            noticias_brutas = rss.buscar(perfil)
            noticias_novas = rss.filtrar_ja_processadas(noticias_brutas, historico_rss)
        except Exception as e:
            erros_perfil.append(f"RSS: {e}")
            noticias_novas = []
            print(f"  [FETCH-RSS] ERRO: {e}")

        # ──────────────────────────────────────────────
        # DECODE: Análise de sentimento das notícias
        # ──────────────────────────────────────────────
        print(f"  [DECODE] Analisando sentimento de {len(noticias_novas)} notícias...")
        noticias_analisadas = []
        if noticias_novas:
            try:
                noticias_analisadas = ia.analisar_sentimentos(noticias_novas)
            except Exception as e:
                erros_perfil.append(f"Sentimento IA: {e}")
                noticias_analisadas = noticias_novas  # gravar sem sentimento
                print(f"  [DECODE] ERRO na IA: {e}")

        # ──────────────────────────────────────────────
        # EXECUTE: Relatório de imagem pública
        # ──────────────────────────────────────────────
        print(f"  [EXECUTE] Gerando relatório de imagem...")
        try:
            relatorio = ia.gerar_relatorio_imagem(
                perfil_nome=nome,
                metricas_fb=dados_meta.get("facebook"),
                metricas_ig=dados_meta.get("instagram"),
                noticias_analisadas=noticias_analisadas,
                historico_seguidores=[]   # pode ser alimentado do Sheets no futuro
            )
        except Exception as e:
            erros_perfil.append(f"Relatório IA: {e}")
            relatorio = {"perfil_nome": nome, "score_imagem_geral": 0,
                         "tendencia": "indefinida", "alertas": [str(e)],
                         "resumo_executivo": "Relatório indisponível.",
                         "data_geracao": datetime.now().isoformat()}
            print(f"  [EXECUTE] ERRO: {e}")

        # ──────────────────────────────────────────────
        # WRITEBACK: Gravar tudo no Google Sheets
        # ──────────────────────────────────────────────
        print(f"  [WRITEBACK] Gravando no Google Sheets...")

        # Buscar último valor de seguidores para calcular crescimento
        seg_ant_fb = sheets.buscar_ultimo_seguidores(pid, "Facebook")
        seg_ant_ig = sheets.buscar_ultimo_seguidores(pid, "Instagram")

        try:
            sheets.gravar_metricas_diarias(
                perfil_id=pid, perfil_nome=nome,
                metricas_fb=dados_meta.get("facebook"),
                metricas_ig=dados_meta.get("instagram"),
                seguidores_anterior_fb=seg_ant_fb,
                seguidores_anterior_ig=seg_ant_ig
            )
        except Exception as e:
            erros_perfil.append(f"Sheets métricas: {e}")
            print(f"  [WRITEBACK] ERRO métricas: {e}")

        try:
            if dados_meta.get("posts_fb"):
                sheets.gravar_posts(pid, nome, dados_meta["posts_fb"], "Facebook")
            if dados_meta.get("posts_ig"):
                sheets.gravar_posts(pid, nome, dados_meta["posts_ig"], "Instagram")
        except Exception as e:
            erros_perfil.append(f"Sheets posts: {e}")
            print(f"  [WRITEBACK] ERRO posts: {e}")

        try:
            if noticias_analisadas:
                sheets.gravar_noticias(noticias_analisadas)
                agregado = MotorIA.calcular_sentimento_agregado(noticias_analisadas)
                sheets.gravar_sentimento_agregado(pid, nome, agregado)
                RSSCandidatoCollector.salvar_historico(historico_rss, noticias_analisadas)
        except Exception as e:
            erros_perfil.append(f"Sheets notícias: {e}")
            print(f"  [WRITEBACK] ERRO notícias: {e}")

        try:
            sheets.gravar_relatorio_ia(pid, relatorio)
        except Exception as e:
            erros_perfil.append(f"Sheets relatório: {e}")
            print(f"  [WRITEBACK] ERRO relatório: {e}")

        # Log de execução
        duracao = time.time() - t_perfil
        status = "ERRO_PARCIAL" if erros_perfil else "SUCESSO"
        sheets.gravar_log(
            tipo="CICLO_COMPLETO",
            perfil_id=pid,
            status=status,
            registros=len(noticias_analisadas),
            duracao=duracao,
            erro="; ".join(erros_perfil) if erros_perfil else "",
        )

        print(f"  [OK] '{nome}' concluído em {duracao:.1f}s. "
              f"Status: {status}")
        if erros_perfil:
            print(f"  [ATENÇÃO] Erros registrados: {erros_perfil}")
        print()

    duracao_total = (datetime.now() - inicio).total_seconds()
    print(f"{'='*60}")
    print(f"[AKE-CICLO] Fim: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
    print(f"[AKE-CICLO] Duração total: {duracao_total:.1f}s")
    print(f"{'='*60}\n")


# ──────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA
# ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Social Intel — Plataforma de Monitoramento"
    )
    parser.add_argument(
        "--agora", action="store_true",
        help="Executa o ciclo uma única vez e sai (sem agendamento)."
    )
    parser.add_argument(
        "--perfil", type=str, default=None,
        help="ID do perfil a processar (ex: perfil_001). Se omitido, processa todos."
    )
    args = parser.parse_args()

    cfg = carregar_config()

    if args.agora:
        print("[MODO] Execução única (--agora)")
        ciclo_completo(cfg, perfil_id_filtro=args.perfil)
        sys.exit(0)

    # Modo agendado
    horarios = cfg["coleta"].get("horarios", ["07:00", "18:00"])
    print(f"[MODO] Agendado nos horários: {horarios}")
    print("[AGUARDANDO] Pressione Ctrl+C para encerrar.\n")

    for horario in horarios:
        schedule.every().day.at(horario).do(
            ciclo_completo, config=cfg, perfil_id_filtro=args.perfil
        )

    # Executar imediatamente ao iniciar
    ciclo_completo(cfg, perfil_id_filtro=args.perfil)

    while True:
        schedule.run_pending()
        time.sleep(60)
