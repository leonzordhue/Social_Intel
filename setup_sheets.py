"""
setup_sheets.py — Criação da estrutura completa do Google Sheets
AKE: executar UMA VEZ antes de iniciar o sistema.
Idempotente: não recria abas que já existem.
"""

import json
import gspread
from google.oauth2.service_account import Credentials

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

# Cabeçalhos de cada aba
ABAS = {
    "Perfis": [
        "ID", "Nome", "Apelidos", "Partido", "Cargo",
        "Municipio_Foco", "Estado_Foco",
        "FB_Page_ID", "FB_Username",
        "IG_Username", "IG_Business_ID", "IG_Tipo",
        "Ativo", "Data_Cadastro"
    ],
    "Metricas_Diarias": [
        "ID", "Data", "Perfil_ID", "Perfil_Nome", "Plataforma",
        "Seguidores", "Seguidores_Anterior", "Crescimento_Abs", "Crescimento_Pct",
        "Posts_Total", "Curtidas_Periodo", "Comentarios_Periodo",
        "Compartilhamentos_Periodo", "Engajamento_Rate",
        "Alcance_Estimado", "Impressoes"
    ],
    "Posts_Recentes": [
        "ID", "Data_Coleta", "Perfil_ID", "Perfil_Nome", "Plataforma",
        "Post_ID", "Data_Post", "Tipo_Midia",
        "Curtidas", "Comentarios", "Compartilhamentos",
        "Alcance", "Impressoes", "Permalink"
    ],
    "Noticias": [
        "ID", "Data_Noticia", "Data_Coleta", "Perfil_ID", "Perfil_Nome",
        "Titulo", "Fonte", "Link", "Descricao",
        "Sentimento", "Score_Sentimento", "Resumo_IA",
        "Municipio_Mencionado", "Termo_Busca"
    ],
    "Sentimentos_Agregados": [
        "ID", "Data", "Perfil_ID", "Perfil_Nome",
        "Positivo_Count", "Positivo_Pct",
        "Neutro_Count", "Neutro_Pct",
        "Negativo_Count", "Negativo_Pct",
        "Score_Medio", "Volume_Total",
        "Tendencia_7d", "Fonte"
    ],
    "Relatorios_IA": [
        "ID", "Data_Geracao", "Perfil_ID", "Perfil_Nome",
        "Score_Imagem_Geral", "Tendencia",
        "Pontos_Fortes", "Pontos_Vulneraveis", "Alertas",
        "Narrativa_Dominante", "Recomendacoes",
        "Resumo_Executivo"
    ],
    "Log_Execucao": [
        "ID", "Timestamp", "Tipo", "Perfil_ID",
        "Status", "Registros_Inseridos",
        "Duracao_Segundos", "Erro", "Detalhes"
    ],
    "Dashboard_Dados": [
        "Chave", "Valor", "Atualizado_Em"
    ]
}

# Formatação de cabeçalhos (verde escuro sobre branco)
HEADER_FORMAT = {
    "backgroundColor": {"red": 0.067, "green": 0.38, "blue": 0.17},
    "textFormat": {
        "foregroundColor": {"red": 1, "green": 1, "blue": 1},
        "bold": True,
        "fontSize": 10
    },
    "horizontalAlignment": "CENTER"
}


def main():
    with open("config.json") as f:
        cfg = json.load(f)

    creds = Credentials.from_service_account_file(
        cfg["google_credentials_path"], scopes=SCOPES
    )
    gc = gspread.authorize(creds)
    sh = gc.open_by_key(cfg["google_sheets_id"])

    abas_existentes = [ws.title for ws in sh.worksheets()]
    print(f"[SETUP] Abas existentes: {abas_existentes}")

    for nome_aba, cabecalho in ABAS.items():
        if nome_aba in abas_existentes:
            print(f"  [SKIP] Aba '{nome_aba}' já existe.")
            continue

        print(f"  [CRIAR] Aba '{nome_aba}'...")
        ws = sh.add_worksheet(title=nome_aba, rows=5000, cols=len(cabecalho) + 2)

        # Inserir cabeçalho
        ws.update([cabecalho], "A1")

        # Formatar cabeçalho
        ws.format(f"A1:{_col_letter(len(cabecalho))}1", HEADER_FORMAT)

        # Congelar linha de cabeçalho
        ws.freeze(rows=1)

        print(f"  [OK] '{nome_aba}' criada com {len(cabecalho)} colunas.")

    # Remover aba padrão "Sheet1" se existir
    try:
        sh.del_worksheet(sh.worksheet("Sheet1"))
        print("  [CLEAN] Aba 'Sheet1' removida.")
    except Exception:
        pass

    print("\n[SETUP CONCLUÍDO] Estrutura do Google Sheets pronta.")
    print(f"URL: https://docs.google.com/spreadsheets/d/{cfg['google_sheets_id']}")


def _col_letter(n: int) -> str:
    """Converte número de coluna (1-based) para letra."""
    result = ""
    while n:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


if __name__ == "__main__":
    main()
