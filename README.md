# BotFlow SaaS — Plataforma de Chatbot Whitelabel

Backend completo em Python/FastAPI para vender chatbots de WhatsApp e Telegram para empresas.
Multi-tenant, billing integrado com Stripe, IA com Groq/Claude.

---

## Stack

| Camada | Tecnologia |
|---|---|
| API | FastAPI + Uvicorn |
| Banco de dados | PostgreSQL + SQLAlchemy async |
| Cache | Redis |
| WhatsApp | Meta Cloud API (oficial) |
| Telegram | Bot API |
| IA | Groq (Llama 3.3-70b) + Anthropic (Claude) |
| Billing | Stripe Subscriptions |
| Containers | Docker Compose |

---

## Estrutura do projeto

```
botflow-saas/
├── app/
│   ├── main.py                        # FastAPI entry point
│   ├── core/config.py                 # Todas as configurações
│   ├── db/database.py                 # Engine + sessão async
│   ├── models/all_models.py           # Tenant, Bot, Flow, Conversation, Billing
│   ├── services/
│   │   ├── auth_service.py            # JWT + bcrypt
│   │   ├── bot_engine.py              # Cérebro do bot (flow + AI)
│   │   ├── channels/
│   │   │   ├── whatsapp_service.py    # Meta Cloud API
│   │   │   └── telegram_service.py   # Telegram Bot API
│   │   ├── ai/ai_service.py           # Groq + Anthropic
│   │   └── billing/billing_service.py # Stripe
│   └── api/routes/
│       ├── auth.py                    # /register /login /me
│       ├── bots.py                    # CRUD bots + ativar
│       ├── flows.py                   # CRUD fluxos
│       ├── conversations.py           # Histórico + transferência
│       ├── analytics.py               # Métricas
│       ├── billing.py                 # Checkout + portal + planos
│       ├── tenants.py                 # Perfil + whitelabel
│       └── webhooks.py                # WA + TG + Stripe
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── .env.example
```

---

## Início rápido

### 1. Clonar e configurar

```bash
git clone https://github.com/seuperfil/botflow-saas
cd botflow-saas
cp .env.example .env
# Edite o .env com suas chaves
```

### 2. Subir com Docker

```bash
docker-compose up -d
```

A API estará disponível em `http://localhost:8000`.
Documentação interativa: `http://localhost:8000/docs`

### 3. Testar localmente com HTTPS (necessário para webhooks)

Instale o [ngrok](https://ngrok.com) e rode:
```bash
ngrok http 8000
# Copie a URL https://xxxx.ngrok.io
```

---

## Planos e preços sugeridos

| Plano | Preço/mês | Bots | Mensagens |
|---|---|---|---|
| Starter | R$ 97 | 1 | 2.000 |
| Pro | R$ 297 | 5 | 10.000 |
| Business | R$ 697 | ilimitados | 50.000 |

**Margem estimada**: custo de IA (Groq) ~R$0,002/mensagem.
Com 50.000 msgs/mês no plano Business: custo ~R$100, receita R$697. Margem 85%.

---

## Como configurar WhatsApp (Meta Cloud API)

1. Acesse [developers.facebook.com](https://developers.facebook.com)
2. Crie um App → WhatsApp Business API
3. Configure o webhook apontando para:
   `https://seudominio.com/webhooks/whatsapp/{bot_id}`
4. Use o `WA_VERIFY_TOKEN` do seu `.env` como token de verificação
5. Salve o `Phone Number ID` e o `Access Token` no cadastro do bot via API

---

## Como configurar Telegram

1. Fale com [@BotFather](https://t.me/BotFather) no Telegram
2. Crie um bot e copie o token
3. Cadastre o bot via `POST /api/bots` com o campo `tg_bot_token`
4. Chame `POST /api/bots/{bot_id}/activate` — o webhook é registrado automaticamente

---

## Como configurar Stripe

1. Crie uma conta em [stripe.com](https://stripe.com)
2. Crie 3 produtos recorrentes (Starter, Pro, Business) e copie os `price_id`
3. Configure o webhook no Stripe Dashboard apontando para:
   `https://seudominio.com/webhooks/stripe`
4. Ative os eventos: `customer.subscription.*` e `invoice.payment_*`

---

## Endpoints principais

### Auth
```
POST /api/auth/register     # Cadastro (inicia trial 14 dias)
POST /api/auth/login        # Login (OAuth2 form)
GET  /api/auth/me           # Dados do tenant logado
```

### Bots
```
GET    /api/bots/           # Listar bots
POST   /api/bots/           # Criar bot
PATCH  /api/bots/{id}       # Atualizar configurações
POST   /api/bots/{id}/activate  # Ativar + registrar webhook TG
DELETE /api/bots/{id}       # Remover bot
```

### Billing
```
GET  /api/billing/plans     # Planos disponíveis (público)
POST /api/billing/checkout  # Criar sessão de pagamento Stripe
POST /api/billing/portal    # Link para gerenciar assinatura
GET  /api/billing/status    # Status da assinatura do tenant
```

### Webhooks (chamados pelos canais, não pelo cliente)
```
GET  /webhooks/whatsapp/{bot_id}  # Verificação Meta
POST /webhooks/whatsapp/{bot_id}  # Mensagens recebidas WA
POST /webhooks/telegram/{bot_id}  # Mensagens recebidas TG
POST /webhooks/stripe             # Eventos de billing
```

---

## Modelo de fluxo (Flow JSON)

```json
{
  "start_node_id": "node_1",
  "nodes": [
    {
      "id": "node_1",
      "type": "buttons",
      "content": "Olá! Como posso ajudar?",
      "options": [
        {"id": "opt_1", "label": "Ver produtos", "trigger": "1", "next_id": "node_2"},
        {"id": "opt_2", "label": "Falar com humano", "trigger": "2", "next_id": "node_3"}
      ]
    },
    {
      "id": "node_2",
      "type": "text",
      "content": "Aqui estão nossos produtos: ...",
      "options": [{"id": "opt_back", "label": "Voltar", "trigger": "voltar", "next_id": "node_1"}]
    },
    {
      "id": "node_3",
      "type": "text",
      "content": "Transferindo para um atendente...",
      "options": []
    }
  ]
}
```

---

## Próximos passos para escalar

- [ ] Painel frontend (Next.js ou React) com onboarding do cliente
- [ ] Editor visual de fluxos (drag-and-drop)
- [ ] Disparo de campanhas em massa (broadcast)
- [ ] Integração com CRMs (HubSpot, RD Station)
- [ ] Relatórios em PDF automáticos por email
- [ ] Revenda: sub-tenants (agência vende para seus clientes)
- [ ] App mobile para atendentes humanos

---

## Licença

MIT — use, modifique e venda livremente.
