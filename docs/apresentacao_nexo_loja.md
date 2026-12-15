# NEXO LOJA
### Sistema de Gestão Operacional para Pequenos Lojistas

**Disciplina:** ES0008 – Programação Orientada a Objetos · **Curso:** Bacharelado em Engenharia de Software – UFCA

**Integrantes informados no material-base:**
- José Felipe dos Santos Souza
- Davi de Oliveira Araujo Gregorio
- Maria Luiza Gonçalves Siqueira
- Diego

> Este roteiro diferencia os fluxos de domínio implementados das partes que ainda não têm persistência ou comandos na CLI.

---

## 1. Problema e contexto

O Nexo Loja propõe uma solução para pequenos estabelecimentos comerciais que precisam organizar produtos, vendas e estoque. Controles manuais podem dificultar a contagem de mercadorias, o registro de entradas e saídas e o planejamento de reposição.

O público-alvo são pequenos comerciantes e funcionários responsáveis pelas operações da loja. A proposta é reunir essas informações em um sistema que evolua de forma incremental.

**Problemas que o sistema pretende atender:**

- Controle de estoque sujeito a erros.
- Cadastro de produtos sem organização por categorias.
- Histórico pouco claro de entradas, saídas e vendas.
- Dificuldade para identificar quando repor mercadorias.

## 2. Objetivos do sistema

O escopo planejado inclui:

- Cadastro de lojas, produtos, categorias, usuários, clientes e fornecedores.
- Controle de saldos e movimentações de estoque.
- Registro de vendas e respectivos itens.
- Pedidos de reposição para fornecedores.
- Políticas configuráveis para sugerir reposição.
- Avisos de estoque abaixo do mínimo.

O repositório já implementa as entidades priorizadas, operações de domínio para estoque, venda e reposição, persistência SQLite do catálogo e uma CLI básica. A integração persistente dos fluxos de venda, estoque e reposição ainda é uma etapa futura.

## 3. Estrutura e arquitetura

A aplicação é desenvolvida em Python, com as camadas `domain`, `application`, `infrastructure` e `presentation` separadas para manter regras de negócio independentes da interface e da persistência.

```text
Nexo_Loja/
├── domain/                          # Entidades e regras de negócio
│   ├── acesso.py
│   ├── catalogo.py
│   ├── estoque.py
│   ├── identidade.py
│   ├── loja.py
│   ├── parceiros.py
│   ├── pedidos.py
│   ├── reposicao.py
│   └── vendas.py
├── application/                     # Casos de uso e portas
├── infrastructure/                  # Adaptador SQLite do catálogo
├── presentation/                    # CLI para cadastro e consulta
├── tests/
│   ├── test_domain.py
│   └── test_operations.py
├── docs/
│   ├── apresentacao_nexo_loja.md
│   ├── modelagem_classes_pendentes.md
│   └── uml/
│       ├── nexo_loja.puml
│       ├── divisao-classes-dominio.md
│       └── diagrama-classes-nexo-loja.svg  # visualização anterior
└── tmp/pdfs/uml-original.png
```

`application/` coordena casos de uso por portas; `infrastructure/` implementa a porta de catálogo com `sqlite3`; `presentation/` chama casos de uso pela CLI. O domínio não importa SQLite nem a interface. Estoque, vendas e reposição ainda não têm persistência SQLite.

## 4. Modelagem orientada a objetos e UML

O diagrama de referência atual é [nexo_loja.puml](uml/nexo_loja.puml). Ele mostra as classes implementadas, suas heranças, associações, multiplicidades, agregações, composições e dependências. [modelagem_classes_pendentes.md](modelagem_classes_pendentes.md) mantém a especificação técnica e as decisões de negócio ainda abertas.

**Classes priorizadas já implementadas:**

- `Loja`: mantém referências ao catálogo, aos usuários e aos fornecedores.
- `Produto`: valida código, descrição, preço e estoque mínimo; usa `Decimal` para preço e pode referenciar `Categoria`.
- `Categoria`: valida e altera nome e descrição.
- `Usuario`: classe abstrata com login normalizado, estado de ativação e senha guardada como hash PBKDF2 com salt.
- `Administrador` e `Atendente`: definem permissões distintas por operação.
- `EntidadeIdentificavel`: fornece identidade UUID imutável.
- `AuditavelMixin`: registra criação, última atualização e histórico de alterações; coopera com a herança múltipla de `Produto` por `super()`.
- `Estoque` e `MovimentacaoEstoque`: aplicam e registram entradas, saídas e estornos; o estoque publica eventos para observadores.
- `Venda` e `ItemVenda`: compõem linhas com preço histórico e permitem cancelar por movimentos de estorno.
- `Cliente`, `Fornecedor`, `PedidoReposicao` e `ItemPedidoReposicao`: representam parceiros e recebimentos parciais.
- `PoliticaReposicao`, suas duas estratégias, `ServicoReposicao` e `FabricaPoliticaReposicao`: executam cálculos intercambiáveis e criam políticas registradas.
- `NotificadorEstoque`: observa movimentos e gera `AlertaEstoque` quando o saldo fica abaixo do mínimo.

O pacote também contém tipos auxiliares já usados pelo domínio: `Permissao`, `RegistroAuditoria` e o protocolo `FornecedorAssociavel`.

**Relações principais do modelo:**

- `Usuario` é abstrata; `Administrador` e `Atendente` implementam autorizações diferentes.
- `Produto` herda de `EntidadeIdentificavel` e `AuditavelMixin`.
- `Produto` referencia opcionalmente uma `Categoria`; a categoria não mantém uma lista inversa de produtos.
- `Loja` agrega referências a produtos e fornecedores, sem controlar o ciclo de vida deles.
- `Estoque` representa o saldo de um produto em uma loja; o limite mínimo fica em `Produto`.
- `Venda` compõe `ItemVenda`; `PedidoReposicao` compõe `ItemPedidoReposicao`.
- `PoliticaReposicao` é o contrato para estratégias de reposição.

O documento técnico ainda identifica decisões que a equipe precisa validar, como a obrigatoriedade de categoria, a unicidade do código de produto e as regras de recebimento parcial.

## 5. Estado atual e demonstração

O catálogo pode ser cadastrado e consultado pela CLI com persistência SQLite. Vendas, estoque e reposição podem ser demonstrados como operações de domínio em memória e pelos testes; ainda não têm persistência SQLite nem comandos próprios na CLI.

Exemplo curto para apresentar associação e permissões:

```python
from decimal import Decimal

from domain import Administrador, Atendente, Categoria, Loja, Permissao, Produto

loja = Loja("Nexo Centro")
categoria = Categoria("Mercearia")
produto = Produto("CAF-001", "Café em grãos", Decimal("19.90"), categoria, 5)
loja.adicionar_produto(produto)

admin = Administrador("Ana", "ana.admin", "senha de demonstração")
atendente = Atendente("Bia", "bia", "senha de demonstração")

print(admin.pode(Permissao.CADASTRAR_PRODUTO))  # True
print(atendente.pode(Permissao.REGISTRAR_VENDA))  # True
print(atendente.pode(Permissao.CADASTRAR_PRODUTO))  # False
```

Uma validação pode ser mostrada ao tentar criar um produto com preço negativo ou código vazio: o domínio lança `ValueError` antes de aceitar os dados.

Para executar os testes da etapa atual:

```powershell
python -B -m unittest discover -s tests -v
```

A suíte contém 37 testes para validações, UUID, auditoria, associações, credenciais, permissões, operações de estoque, venda e pedido, polimorfismo, Strategy, Factory, Observer, CLI e SQLite. Na execução desta revisão, os testes passaram.

**Limite atual da demonstração:** a CLI e o SQLite cobrem o catálogo. As operações de venda, movimentação, reposição e alerta existem no domínio, mas os dados são mantidos em memória e não há comandos CLI para esses fluxos.

## 6. Decisões de design e próximos passos

As decisões já refletidas no código e na modelagem incluem:

- Cada classe mantém uma responsabilidade delimitada; `Loja` associa entidades, sem fazer vendas ou movimentar estoque.
- `Produto` armazena o preço com `Decimal` e guarda o parâmetro de estoque mínimo.
- `Estoque` é responsável por saldo e movimentações, com saldo separado por loja e produto.
- A identidade é UUID e não depende de campos mutáveis, como nome ou código.
- `Usuario` define o contrato abstrato de permissão; cada perfil autoriza apenas as operações atribuídas a ele.
- Senhas não ficam em texto puro.
- O histórico de auditoria é genérico e não contém regras específicas de produto.
- O novo PlantUML é a fonte de verdade; o SVG existente é uma visualização anterior.

**Padrões implementados:**

- **Strategy:** `ServicoReposicao` já delega o cálculo a `PoliticaReposicao`; as estratégias concretas de estoque mínimo e consumo médio podem ser trocadas em execução.
- **Factory:** `FabricaPoliticaReposicao` já seleciona políticas registradas a partir de configuração validada e permite adicionar novos criadores.
- **Observer:** `Estoque` já publica movimentações por `ObservadorEstoque`; `NotificadorEstoque` coleta alertas e pode encaminhá-los por callback injetado.

**Próximos passos:**

1. Persistir estoque, movimentações, vendas e pedidos com transações adequadas.
2. Acrescentar comandos CLI para os fluxos já modelados no domínio.
3. Validar com a equipe regras pendentes de categoria, código, estados e reposição.
4. Definir retenção de auditoria e persistência de notificações.
5. Harmonizar a divisão sugerida de classes com os integrantes e evidências reais.

## 7. Equipe e evidências de contribuição

O texto-base desta apresentação informa quatro integrantes, enquanto [divisao-classes-dominio.md](uml/divisao-classes-dominio.md) contém uma divisão sugerida para três integrantes e atribui classes de forma diferente. Por exemplo, o texto-base coloca Produto com José, Vendas com Davi e Fornecedor com Maria; a divisão no repositório coloca Produto com Davi, Vendas com Maria e Fornecedor com José. O texto-base também inclui Diego, ausente na tabela existente. A equipe deve confirmar nomes e responsabilidades antes de apresentar uma atribuição individual como definitiva.

O histórico consultado durante a revisão tinha dois commits, ambos atribuídos a José Felipe dos Santos Souza. Isso registra a autoria desses commits, mas não comprova sozinho a divisão de atividades nem as contribuições individuais nas tarefas acadêmicas.

| Integrante informado no roteiro | Responsabilidades propostas no texto-base | Evidência a selecionar com a equipe |
| --- | --- | --- |
| José Felipe dos Santos Souza | Loja, Produto, Categoria, Usuario, Administrador, Atendente, EntidadeIdentificavel e AuditavelMixin | Código ou documentação efetivamente produzidos e commits relacionados |
| Davi de Oliveira Araujo Gregorio | Estoque, movimentações, vendas, itens de venda e Cliente | Classes, testes ou commits efetivamente produzidos |
| Maria Luiza Gonçalves Siqueira | Fornecedor, pedidos de reposição, políticas, serviço e fábrica | Classes, testes ou commits efetivamente produzidos |
| Diego | SQLite, CLI, integração, NotificadorEstoque e Observer | Arquivos, testes ou commits efetivamente produzidos |

Use a tabela como pauta de confirmação, não como comprovação automática. Na apresentação, cada integrante deve mostrar os arquivos, testes, commits ou decisões de design que realmente realizou.

## 8. Considerações finais

O Nexo Loja possui classes de domínio, casos de uso, persistência SQLite do catálogo, CLI básica, UML e testes automatizados. Já é possível demonstrar validação, identidade, auditoria, permissões, operações em memória, padrões de projeto e separação de camadas.

O próximo passo é persistir e expor pela CLI os fluxos de estoque, venda e reposição que hoje funcionam em memória, mantendo as responsabilidades registradas no modelo.
