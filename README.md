# Cardápio Digital

Cardápio online para restaurante, com pedido para entrega, frete calculado pela distância, acompanhamento do preparo, balcão com tela para a TV e painel do restaurante. Cada restaurante personaliza nome, logo, cor e redes sociais pelo próprio painel, sem mexer no código. A demonstração é a **Casa Roma**, uma cantina fictícia de Campinas.

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![Jinja2](https://img.shields.io/badge/Jinja2-templates-B41717?logo=jinja&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-banco-003B57?logo=sqlite&logoColor=white)
![Bootstrap 5](https://img.shields.io/badge/Bootstrap-5.3-7952B3?logo=bootstrap&logoColor=white)
![Chart.js](https://img.shields.io/badge/Chart.js-4-FF6384?logo=chartdotjs&logoColor=white)
![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green)
[![CI](https://github.com/LeandroMirandaDev/cardapio-digital/actions/workflows/ci.yml/badge.svg)](https://github.com/LeandroMirandaDev/cardapio-digital/actions/workflows/ci.yml)

> Projeto pessoal de estudo. Os dados dos prints e do banco de exemplo são fictícios.

## Telas

| Cardápio | Cardápio no escuro |
|---|---|
| ![Cardápio no tema claro](docs/prints/cardapio-claro.jpg) | ![Cardápio no tema escuro, com vidro fumê](docs/prints/cardapio-escuro.jpg) |
| **Sacola e pagamento** | **Entrar ou criar conta** |
| ![Sacola com endereço de entrega e formas de pagamento](docs/prints/sacola-escuro.jpg) | ![Tela de login com abas em controle segmentado](docs/prints/login-escuro.jpg) |

| No celular | Convite para cadastro | Pedido no fogo |
|---|---|---|
| ![Cardápio no celular](docs/prints/celular-cardapio.jpg) | ![Convite para cadastro com ilustração de cadeira](docs/prints/celular-convite.jpg) | ![Acompanhamento do pedido com ilustração de panela](docs/prints/celular-pedido.jpg) |

### Painel do restaurante

| Pedidos | Relatórios |
|---|---|
| ![Lista de pedidos com status](docs/prints/admin-pedidos-escuro.jpg) | ![Relatórios com faturamento da semana](docs/prints/admin-relatorios.jpg) |
| **Balcão** | **Cardápio** |
| ![Balcão com pedidos na cozinha e prontos](docs/prints/admin-balcao-escuro.jpg) | ![Cadastro de pratos por categoria](docs/prints/admin-cardapio.jpg) |

## O problema

Restaurante pequeno costuma receber pedido pelo WhatsApp e anotar à mão. O custo aparece em três lugares. Um é o pedido anotado errado. Outro é o frete combinado no chute, diferente a cada atendente. O terceiro é o cliente que manda mensagem perguntando "já saiu?", e no balcão a pessoa que não sabe se o lanche dela está pronto.

O Cardápio Digital junta essas pontas: o cliente monta o pedido sozinho, o frete sai da distância real, o andamento aparece na tela do cliente e, no balcão, uma TV chama quem já pode retirar.

## Como funciona

- **Cardápio**: pratos por categoria (prato do dia, marmitas, bebidas e sobremesas), com busca. Visitante vê tudo; para pedir, o site convida a criar conta.
- **Sacola**: endereço salvo no perfil, frete calculado na hora (ou pela localização do navegador) e escolha entre PIX, crédito ou débito.
- **Pagamento**: integração com o Stripe (PIX e cartão), quando as chaves estão no `.env`.
- **Acompanhamento**: o cliente vê o pedido passar por recebido, na cozinha, saiu para entrega e entregue. A página se atualiza sozinha, e ele confirma o recebimento com um toque.
- **Balcão**: o atendente registra pedidos pagos na hora. Uma página pública, aberta na Smart TV, mostra quem está em preparo e quem já pode retirar.
- **Painel**: cardápio, pedidos, balcão, relatórios, dados do restaurante e QR Code para as mesas.

### Cálculo do frete

A distância entre o restaurante e o cliente é calculada em linha reta (fórmula de Haversine), com as coordenadas obtidas do endereço:

- **R$ 5 a cada 5 km iniciados**: até 5 km, R$ 5; de 5 a 10 km, R$ 10; e assim por diante.
- Sem coordenadas do restaurante ou do cliente, o frete aparece como **"a calcular"**, nunca como grátis.
- O endereço vira coordenada pelo Google Maps (se houver chave) ou pelo OpenStreetMap.

### Personalização por restaurante

Tudo o que identifica o restaurante vem do painel, em **Restaurante e marca**:

- **Nome, descrição, endereço e contato.**
- **Logo**: PNG, SVG, JPG ou WEBP. Sem logo, o site mostra a inicial do nome.
- **Cor da marca**: usada com parcimônia (preço, inicial, contador da sacola, gráficos).
- **Redes sociais**: Instagram, Facebook e YouTube. O WhatsApp sai do telefone cadastrado, e redes em branco não aparecem.

O visual tem tema claro (neumorfismo perolado) e escuro (vidro fumê), com a escolha do visitante guardada no navegador.

### Segurança

- Senhas com **PBKDF2-SHA256** (600 mil iterações). Senhas antigas em texto puro são convertidas no primeiro login.
- O login responde igual para e-mail inexistente e senha errada, sem revelar quem tem conta.
- Cada cliente só vê e confirma os **próprios** pedidos.
- Páginas e endpoints do painel passam por uma dependência de autenticação: páginas redirecionam para o login, e a API responde `401` em JSON.
- Sessão em cookie assinado; chaves e senha do admin ficam no `.env`, fora do repositório.

## Arquitetura

```
cardapio-digital/
├── app/
│   ├── main.py        cria o app, sessão, Swagger e registra as rotas
│   ├── config.py      configurações lidas do .env
│   ├── database.py    conexão SQLite por requisição, tabelas e migrações
│   ├── seed.py        Casa Roma de exemplo (dados fictícios)
│   ├── web.py         render, flash e url_for no estilo Flask
│   ├── deps.py        autenticação de cliente e admin
│   ├── services/      regras sem HTTP: frete, CEP, senhas, uploads
│   └── routers/       cardápio, auth, carrinho, pagamento, pedidos, admin, balcão
├── templates/         páginas Jinja2 (site e painel) e ilustrações
├── static/            CSS do tema, JS, fotos dos pratos e logo
├── tests/             testes com pytest
├── docs/              prints e o script que os gera
└── Dockerfile
```

O projeto começou em **Flask** e foi migrado para **FastAPI** mantendo os templates. Uma camada pequena (`app/web.py`) reproduz `render_template`, `flash` e `url_for` do Flask; assim as páginas continuaram as mesmas, enquanto as regras passaram para rotas tipadas, dependências de autenticação e serviços separados.

## Pilha

Backend em **Python 3.12** com **FastAPI**, Pydantic Settings, Jinja2 e SQLite. Sessão com `SessionMiddleware` (cookie assinado). Pagamentos com **Stripe**; CEP pelo ViaCEP (com BrasilAPI de reserva); geocodificação pelo Google Maps ou OpenStreetMap. Frontend com Jinja2, **Bootstrap 5**, CSS próprio para o tema e **Chart.js** nos relatórios. Testes com **pytest** e GitHub Actions.

## Como rodar

**Pré-requisitos**: Python 3.12 (ou 3.10+).

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
cp .env.example .env             # troque SECRET_KEY e ADMIN_PASSWORD
python -m uvicorn app.main:app --reload
```

| Endereço | O que é |
|---|---|
| http://127.0.0.1:8000 | Site do restaurante |
| http://127.0.0.1:8000/admin | Painel (usuário e senha do `.env`) |
| http://127.0.0.1:8000/express/tela_publica | Tela do balcão para a TV |
| http://127.0.0.1:8000/docs | Swagger |

Na primeira execução o banco é criado com a Casa Roma de exemplo: 10 pratos, 5 clientes e pedidos dos últimos dias. Para entrar como cliente, use `ana@exemplo.com` com a senha `demo1234`. Para recomeçar do zero, apague o `menu.db`; ele é recriado na próxima abertura. Com `DADOS_EXEMPLO=false` no `.env`, o banco começa vazio.

### Abrindo no VS Code

1. Abra a pasta do projeto (**File → Open Folder**).
2. **Ctrl+Shift+P** (no Mac, **Cmd+Shift+P**) → *Python: Select Interpreter* → escolha o que aparece com `.venv`.
3. Rode os comandos acima no terminal integrado.

Se o terminal mostrar `(base)` antes de `(.venv)`, o Conda está ativo junto e pode usar o Python errado. Rode `conda deactivate` antes de ativar o `.venv`. Usar sempre `python -m pip` e `python -m uvicorn` evita esse problema.

### Docker

```bash
docker build -t cardapio-digital .
docker run -p 8000:8000 --env-file .env -v cardapio-dados:/dados cardapio-digital
```

O banco fica no volume `cardapio-dados` e sobrevive à recriação do container.

## Pontos de extremidade

A maior parte do sistema são páginas HTML. Os endpoints abaixo respondem JSON (ou imagem) e são usados pelo JavaScript das telas.

| Método | Rota | O que faz |
|---|---|---|
| GET | `/api/quem_somos` | Informações do restaurante |
| POST | `/api/quem_somos` | Atualizar informações e marca (admin) |
| GET | `/verificar_coordenadas` | Coordenadas cadastradas do restaurante |
| GET | `/qrcode` | QR Code que abre o cardápio (PNG) |
| GET | `/buscar_cep/{cep}` | Endereço pelo CEP (ViaCEP, BrasilAPI de reserva) |
| GET | `/calcular_frete` | Frete do restaurante até uma coordenada |
| POST | `/salvar_localizacao` | Guardar a localização do cliente |
| GET | `/api/usuario` | Dados do cliente logado |
| GET | `/express/auto_refresh` | Pedidos ativos para a tela da TV |
| POST | `/express/novo_pedido` | Criar pedido de balcão (admin) |
| POST | `/express/atualizar_status/{id}` | Mudar status de um pedido de balcão (admin) |
| POST | `/express/finalizar/{id}` | Marcar como entregue (admin) |
| POST | `/express/cancelar/{id}` | Cancelar (admin) |
| GET | `/express/detalhes/{id}` | Detalhes e itens de um pedido (admin) |
| GET | `/saude` | Verificar se o app está no ar |

## Documentação da API

Com o app rodando, o Swagger UI fica em http://127.0.0.1:8000/docs, o ReDoc em `/redoc` e o esquema OpenAPI em `/openapi.json`. A autenticação é a mesma do site: entre em `/auth` no mesmo navegador e o Swagger passa a usar o cookie da sessão.

![Swagger UI do Cardápio Digital](docs/prints/swagger.jpg)

## Testes

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

Cada teste roda com um banco novo numa pasta temporária. Os testes cobrem:

- **Cliente**: cadastro com senha protegida, conversão de senha antiga, login sem revelar e-mails, convite para visitante, pedido da sacola ao acompanhamento, bloqueio do pedido de outro cliente e "pedir de novo".
- **Painel**: login obrigatório em páginas e API, mudança de status, balcão do pedido à entrega e cadastro de pratos.
- **Regras**: frete por faixa, distância, valores em reais e Swagger mostrando só a API.

O workflow em `.github/workflows/ci.yml` roda os testes a cada push e pull request.

Os prints deste README são gerados por `docs/tools/capturar.py`, que sobe o app com os dados de exemplo e fotografa as telas:

```bash
python -m pip install playwright && python -m playwright install chromium
python docs/tools/capturar.py
```

## Limitações conhecidas

- **O pagamento é confirmado pelo retorno do navegador**, não por webhook do Stripe. Funciona para demonstração, mas em produção a confirmação precisa vir do Stripe.
- **Um único usuário admin**, definido no `.env`. Não há cadastro de funcionários nem níveis de acesso.
- **Sem recuperação de senha** para clientes.
- **O frete usa distância em linha reta**, não a rota real pelas ruas.
- **SQLite** atende bem um restaurante, mas não várias instâncias do app ao mesmo tempo.
- **A sacola fica no cookie da sessão**, que tem limite de tamanho; pedidos muito grandes podem não caber.
- **Ajustar o ponto do restaurante clicando no mapa** só funciona com chave do Google Maps. Sem ela, o mapa usa OpenStreetMap só para visualização.

## Próximos passos

- Confirmar pagamentos por webhook do Stripe.
- Contas para funcionários, com papéis (cozinha, balcão, gerência).
- Frete pela rota real e por faixas configuráveis no painel.
- Avisar o cliente por WhatsApp ou notificação quando o status mudar.
- Um segundo estilo visual, mais descontraído (claymorphism), para lanchonetes, sorveterias e docerias.
- Migrar para PostgreSQL com migrações versionadas.

## Autor

**Leandro Alves Miranda**

Desenvolvedor em formação com foco em IA, automação e segurança.

[LinkedIn](https://www.linkedin.com/in/leandro-alves-miranda-5a4101367) · [GitHub](https://github.com/LeandroMirandaDev)
