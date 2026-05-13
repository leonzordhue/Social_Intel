# SOCIAL INTEL — GUIA COMPLETO DE IMPLANTAÇÃO
## Plataforma de Monitoramento de Perfis | Facebook + Instagram

> Versão 1.0 — Arquitetura AKE UFT-1.0 | Padrão REFERENCIA_BUSCADOR

---

## VISÃO GERAL DA ARQUITETURA

```
┌────────────────────────────────────────────────────────────────┐
│  CAMADA 0 — config.json (quem monitorar)                       │
└────────────────────────────┬───────────────────────────────────┘
                             │
┌────────────────────────────▼───────────────────────────────────┐
│  CAMADA 1 — Coletores Python                                   │
│  • meta_api.py      → Meta Graph API (FB Pages + IG Business) │
│  • rss_noticias.py  → Google News RSS (notícias)              │
└────────────────────────────┬───────────────────────────────────┘
                             │
┌────────────────────────────▼───────────────────────────────────┐
│  CAMADA 2 — Motor IA (motores/sentimento_ia.py)                │
│  • Análise de sentimento das notícias (Claude API)             │
│  • Geração de relatório executivo de imagem pública            │
└────────────────────────────┬───────────────────────────────────┘
                             │
┌────────────────────────────▼───────────────────────────────────┐
│  CAMADA 3 — Google Sheets (backend gratuito)                   │
│  • Metricas_Diarias   • Noticias   • Posts_Recentes            │
│  • Sentimentos_Agregados   • Relatorios_IA   • Log_Execucao    │
└────────────────────────────┬───────────────────────────────────┘
                             │
┌────────────────────────────▼───────────────────────────────────┐
│  CAMADA 4 — Dashboard HTML (index.html — GitHub Pages)         │
│  • KPIs   • Gráficos Chart.js   • Mapa Leaflet                 │
│  • Feed de notícias com IA   • Relatório executivo             │
└────────────────────────────────────────────────────────────────┘
```

---

## ESTRUTURA DE ARQUIVOS

```
social_intel/
├── config_template.json       ← copiar para config.json e preencher
├── config.json                ← NÃO versionar no Git
├── credenciais_google.json    ← NÃO versionar no Git
├── requirements.txt
├── setup_sheets.py            ← executar UMA VEZ
├── main.py                    ← ponto de entrada
├── index.html                 ← dashboard (publicar no GitHub Pages)
├── historico_noticias.json    ← cache local (gerado automaticamente)
├── coletores/
│   ├── __init__.py
│   ├── meta_api.py
│   └── rss_noticias.py
├── motores/
│   ├── __init__.py
│   └── sentimento_ia.py
└── backend/
    ├── __init__.py
    └── sheets_writer.py
```

---

## PASSO 0 — PRÉ-REQUISITOS

### 0.1 Python
Instalar Python 3.11+. Verificar:
```bash
python --version
```

### 0.2 Criar ambiente virtual
```bash
cd social_intel
python -m venv venv

# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate

# Instalar dependências
pip install -r requirements.txt
```

### 0.3 Criar arquivos `__init__.py` (necessários para imports)
```bash
# Windows
type nul > coletores\__init__.py
type nul > motores\__init__.py
type nul > backend\__init__.py

# Linux/Mac
touch coletores/__init__.py motores/__init__.py backend/__init__.py
```

---

## PASSO 1 — GOOGLE CLOUD (Service Account)

### 1.1 Criar projeto no Google Cloud Console
1. Acessar https://console.cloud.google.com
2. Clicar em **"Novo Projeto"** → dar um nome (ex: "social-intel")
3. Aguardar criação

### 1.2 Ativar APIs necessárias
No menu lateral: **APIs e Serviços → Biblioteca**

Ativar as duas:
- **Google Sheets API**
- **Google Drive API**

### 1.3 Criar Service Account
1. **APIs e Serviços → Credenciais → Criar Credenciais → Conta de Serviço**
2. Nome: `social-intel-sa`
3. Papel: **Editor**
4. Após criar: clicar na SA → aba **Chaves → Adicionar Chave → JSON**
5. O arquivo JSON será baixado automaticamente
6. Renomear para `credenciais_google.json` e mover para a pasta `social_intel/`

⚠️ **NUNCA** versionar este arquivo no Git.

### 1.4 Criar a planilha no Google Sheets
1. Acessar https://sheets.google.com
2. Criar nova planilha em branco
3. Nomear: "Social Intel — [Nome do Projeto]"
4. Copiar o **ID da planilha** da URL:
   ```
   https://docs.google.com/spreadsheets/d/[ESTE_É_O_ID]/edit
   ```

### 1.5 Compartilhar com a Service Account
1. Na planilha → botão **Compartilhar**
2. Adicionar o e-mail da SA (encontrado no JSON, campo `client_email`)
3. Permissão: **Editor**

### 1.6 Tornar a planilha pública (para o Dashboard ler)
1. Na planilha → **Arquivo → Compartilhar → Publicar na Web**
2. Ou: Compartilhar → **"Qualquer pessoa com o link" → Leitor**

---

## PASSO 2 — META FOR DEVELOPERS (Facebook + Instagram)

### 2.1 Criar App Meta
1. Acessar https://developers.facebook.com
2. **Meus Apps → Criar App**
3. Tipo: **Business**
4. Nome: "Social Intel Monitor"

### 2.2 Adicionar produtos ao App
No painel do app, adicionar:
- **Facebook Login**
- **Instagram Graph API**
- **Pages API**

### 2.3 Configurar permissões necessárias
Em **App Review → Permissões e Recursos**, solicitar:
- `pages_read_engagement`
- `pages_show_list`
- `read_insights`
- `instagram_basic`
- `instagram_manage_insights`

> **Nota**: Em modo de desenvolvimento, o app funciona apenas para o
> próprio administrador e contas de teste. Para monitorar páginas de
> terceiros, é necessário passar pelo **App Review** da Meta.

### 2.4 Gerar Page Access Token de Longa Duração

**Passo A — User Access Token via Graph API Explorer:**
1. Acessar: https://developers.facebook.com/tools/explorer/
2. Selecionar o app
3. Adicionar permissões: `pages_read_engagement`, `pages_show_list`
4. Gerar Access Token

**Passo B — Converter para Long-Lived Token (60 dias):**
```bash
curl -X GET "https://graph.facebook.com/v21.0/oauth/access_token?
  grant_type=fb_exchange_token&
  client_id=SEU_APP_ID&
  client_secret=SEU_APP_SECRET&
  fb_exchange_token=SEU_USER_TOKEN"
```

**Passo C — Obter Page Access Token (não expira):**
```bash
curl "https://graph.facebook.com/v21.0/me/accounts?access_token=LONG_LIVED_TOKEN"
```
Copiar o `access_token` da página desejada.

**Passo D — Obter Page ID:**
```bash
curl "https://graph.facebook.com/v21.0/NOME_DA_PAGINA?fields=id,name&access_token=PAGE_TOKEN"
```

### 2.5 Obter Instagram Business ID
Se a conta Instagram estiver vinculada a uma página do Facebook:
```bash
curl "https://graph.facebook.com/v21.0/PAGE_ID?
  fields=instagram_business_account&
  access_token=PAGE_TOKEN"
```
O retorno incluirá `{"instagram_business_account": {"id": "IG_ID"}}`.

---

## PASSO 3 — ANTHROPIC API (IA)

### 3.1 Obter API Key
1. Acessar https://console.anthropic.com
2. **API Keys → Create Key**
3. Copiar a chave (começa com `sk-ant-...`)

### 3.2 Configurar como variável de ambiente (recomendado)
```bash
# Windows
set ANTHROPIC_API_KEY=sk-ant-...

# Linux/Mac
export ANTHROPIC_API_KEY=sk-ant-...
```

Ou informar diretamente no `config.json` (campo `anthropic_api_key`).

---

## PASSO 4 — CONFIGURAR O PROJETO

### 4.1 Copiar e preencher config.json
```bash
cp config_template.json config.json
```

Editar `config.json` com todos os dados obtidos nos passos anteriores:
- `google_sheets_id`: ID copiado da URL da planilha
- `google_credentials_path`: `"credenciais_google.json"`
- `meta_access_token`: Page Access Token obtido no passo 2.4C
- `meta_app_id` e `meta_app_secret`: credenciais do app Meta
- `anthropic_api_key`: chave da Anthropic (ou remover e usar variável de ambiente)
- Array `perfis`: preencher com os dados de cada perfil a monitorar

### 4.2 Criar estrutura do Google Sheets
```bash
python setup_sheets.py
```

Saída esperada:
```
[SETUP] Abas existentes: []
  [CRIAR] Aba 'Perfis'...
  [OK] 'Perfis' criada com 14 colunas.
  [CRIAR] Aba 'Metricas_Diarias'...
  ...
[SETUP CONCLUÍDO] Estrutura do Google Sheets pronta.
```

---

## PASSO 5 — PRIMEIRO CICLO DE COLETA

### 5.1 Executar coleta manual (teste)
```bash
python main.py --agora
```

Isso executa um ciclo completo imediatamente. Verificar no terminal:
- `[OK]` para cada etapa concluída
- `[ERRO]` indicam problemas a corrigir

### 5.2 Verificar dados no Google Sheets
Abrir a planilha e verificar:
- Aba `Metricas_Diarias`: linhas com seguidores de FB e IG
- Aba `Noticias`: notícias coletadas com sentimento
- Aba `Relatorios_IA`: relatório executivo
- Aba `Log_Execucao`: registro da execução

### 5.3 Testar um perfil específico
```bash
python main.py --agora --perfil perfil_001
```

---

## PASSO 6 — CONFIGURAR O DASHBOARD (index.html)

### 6.1 Obter os GIDs das abas do Sheets

Para cada aba da planilha, o GID está na URL ao clicar nela:
```
...spreadsheets/d/ID/edit#gid=1234567890
```

### 6.2 Editar o index.html

Localizar no JavaScript do `index.html`:

```javascript
const CONFIG = {
  SHEETS_ID: "SEU_GOOGLE_SHEETS_ID_AQUI",
  GID: {
    Metricas_Diarias:      "0",         // substituir pelo GID real
    Noticias:              "100000001", // substituir pelo GID real
    Sentimentos_Agregados: "100000002", // substituir pelo GID real
    Relatorios_IA:         "100000003", // substituir pelo GID real
    Posts_Recentes:        "100000004", // substituir pelo GID real
    Perfis:                "100000005", // substituir pelo GID real
  }
};
```

Substituir `SEU_GOOGLE_SHEETS_ID_AQUI` e cada GID pelos valores reais.

### 6.3 Publicar no GitHub Pages

```bash
# Criar repositório no GitHub (ex: social-intel-dashboard)
git init
git add index.html
git commit -m "Dashboard Social Intel v1.0"
git branch -M main
git remote add origin https://github.com/SEU_USUARIO/social-intel-dashboard.git
git push -u origin main
```

No GitHub: **Settings → Pages → Source: main → /root**

O dashboard ficará disponível em:
`https://SEU_USUARIO.github.io/social-intel-dashboard`

---

## PASSO 7 — AUTOMAÇÃO (Execução contínua)

### 7.1 Windows — Task Scheduler

Criar arquivo `executar.bat`:
```bat
@echo off
cd /d C:\CAMINHO\COMPLETO\social_intel
call venv\Scripts\activate
python main.py --agora
```

Abrir **Agendador de Tarefas**:
1. Criar Tarefa Básica
2. Disparador: Diário → repetir a cada 12 horas
3. Ação: Iniciar programa → `executar.bat`

### 7.2 Linux/Mac — cron

```bash
crontab -e

# Executar às 07:00 e 18:00 todos os dias
0 7,18 * * * cd /caminho/social_intel && venv/bin/python main.py --agora >> /tmp/social_intel.log 2>&1
```

---

## PASSO 8 — MANUTENÇÃO E OPERAÇÃO

### Adicionar novo perfil
1. Editar `config.json` → adicionar objeto no array `perfis`
2. Executar `python main.py --agora --perfil ID_DO_NOVO_PERFIL`

### Limpar histórico RSS (forçar recoleta)
```bash
del historico_noticias.json   # Windows
rm historico_noticias.json    # Linux/Mac
```

### Verificar saúde do sistema
Aba `Log_Execucao` no Sheets. Colunas a observar:
- `Status`: deve ser `SUCESSO` ou `ERRO_PARCIAL`
- `Erro`: se preenchido, indica o problema
- `Registros_Inseridos`: número de notícias novas encontradas

### Renovar tokens Meta
Page Access Tokens derivados de Long-Lived User Tokens são válidos enquanto
o usuário não revogar o acesso. Verificar validade em:
https://developers.facebook.com/tools/debug/accesstoken/

---

## DIAGNÓSTICO DE ERROS COMUNS

| Erro | Causa | Solução |
|------|-------|---------|
| `Meta API Error 190` | Token expirado | Gerar novo Page Token (Passo 2.4) |
| `Meta API Error 200` | Permissão insuficiente | Solicitar permissão no App Review |
| `HTTP 403 ao buscar aba` | Planilha não pública | Configurar compartilhamento público |
| `Aba 'X' não encontrada` | setup_sheets não executado | Rodar `python setup_sheets.py` |
| `Análise indisponível` | Anthropic API sem crédito | Verificar saldo em console.anthropic.com |
| Dashboard sem dados | GID errado no HTML | Verificar GIDs nas abas do Sheets |
| `IG Business ID não encontrado` | Conta IG não vinculada à página FB | Vincular conta IG no Business Manager |

---

## LIMITAÇÕES CONHECIDAS (Lei 3 AKE — Atrator Inatingível)

1. **Contas Instagram pessoais** não são cobertas pela Graph API.
   Solução: o candidato deve converter para conta Creator (gratuito).

2. **App Review da Meta** pode demorar 1-4 semanas para permissões avançadas.
   Solução: durante o desenvolvimento, testar com contas próprias.

3. **Google News RSS** retorna máximo de ~100 resultados por termo.
   Solução: termos de busca bem específicos (já implementado).

4. **Análise de sentimento** tem custo de API proporcional ao volume de notícias.
   Estimativa: ~R$ 0,05 por ciclo de 20 notícias com Claude Sonnet.

---

## RESUMO DO FLUXO COMPLETO

```
1. python setup_sheets.py          ← UMA VEZ
2. Configurar config.json          ← UMA VEZ por ambiente
3. python main.py --agora          ← TESTE inicial
4. Verificar dados no Sheets       ← VALIDAÇÃO
5. Configurar GIDs no index.html   ← UMA VEZ
6. Publicar index.html no GitHub   ← UMA VEZ
7. Agendar main.py (Task/cron)     ← AUTOMAÇÃO
8. Acessar dashboard online        ← OPERAÇÃO CONTÍNUA
```
