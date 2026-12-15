# Nexo Loja

Sistema de gestão operacional para pequenos lojistas, desenvolvido em Python
para a disciplina ES0008 — Programação Orientada a Objetos, no Bacharelado em
Engenharia de Software da UFCA.

O projeto mantém o domínio separado de casos de uso, persistência e interface.
O catálogo já pode ser cadastrado e consultado pela CLI com SQLite. Estoque,
vendas, pedidos e reposição possuem regras de domínio e testes, mas seus dados
ainda vivem em memória; ainda não há persistência ou comandos CLI para esses
fluxos.

## Requisitos

- Python 3.10 ou superior.
- Bibliotecas da instalação padrão do Python; não é necessário instalar
  dependências externas.

## Executar a CLI do catálogo

Na raiz do repositório:

```powershell
python -m presentation.cli cadastrar-produto CAF-001 "Café em grãos" 19.90 --estoque-minimo 5
python -m presentation.cli listar-produtos
```

Por padrão, o SQLite cria `nexo_loja.sqlite3` no diretório atual. Para escolher
outro arquivo, passe `--db` após o comando:

```powershell
python -m presentation.cli listar-produtos --db loja.sqlite3
```

## Executar os testes

```powershell
python -B -m unittest discover -s tests -v
```

Os testes cobrem validações, permissões, auditoria, associações, movimentos,
vendas, recebimentos parciais, estratégias, Factory, Observer, CLI e
persistência do catálogo.

## Organização atual

```text
domain/           Entidades, regras de negócio e contratos do domínio
application/      Casos de uso e portas de repositório
infrastructure/   Adaptador SQLite do catálogo
presentation/     CLI para cadastrar e consultar produtos
tests/            Testes automatizados com unittest
docs/             Apresentação, UML e decisões de modelagem
```

O domínio não importa `application`, SQLite ou apresentação. Casos de uso
dependem de `ProdutoRepositorio`, um protocolo; o adaptador SQLite satisfaz
esse contrato. A CLI chama casos de uso e não contém regras de validação do
catálogo.

## Classes e relações implementadas

- `Loja` mantém associações controladas com produtos, usuários e fornecedores.
- `Produto` valida código, descrição, preço decimal e estoque mínimo; pode
  referenciar uma `Categoria`.
- `Usuario` é abstrata; `Administrador` e `Atendente` concedem permissões
  diferentes. A senha é guardada como hash PBKDF2 com salt.
- `EntidadeIdentificavel` fornece UUID; `AuditavelMixin` oferece datas e
  histórico genérico por herança múltipla cooperativa em `Produto`.
- `Estoque` mantém um saldo por loja e produto, compõe o histórico de
  `MovimentacaoEstoque` e publica movimentos para observadores.
- `Venda` compõe `ItemVenda`; cada item preserva o preço usado na venda.
- `PedidoReposicao` compõe `ItemPedidoReposicao` e aceita recebimentos parciais
  sem exceder a quantidade solicitada.
- `Loja` agrega referências a `Produto` e `Fornecedor`; essas associações não
  apagam os objetos quando removidas.

## Padrões e SOLID no código

- **Strategy:** `ServicoReposicao` recebe `PoliticaReposicao` e executa tanto
  `ReposicaoPorEstoqueMinimo` quanto `ReposicaoPorConsumoMedio`.
- **Factory:** `FabricaPoliticaReposicao` cria estratégias registradas e aceita
  novos criadores sem alterar o serviço.
- **Observer:** `Estoque` publica `MovimentacaoEstoque` por meio do contrato
  `ObservadorEstoque`; `NotificadorEstoque` gera `AlertaEstoque` sem acoplar
  estoque a e-mail, CLI ou SQLite.
- **SRP:** `Produto` valida catálogo; `Estoque` altera saldos; cada caso de uso
  coordena uma operação específica. `RegistrarVenda` valida o perfil antes de
  delegar a finalização à entidade.
- **OCP e LSP:** novas estratégias podem ser registradas na Factory e usadas
  pelo serviço através da abstração comum, mantendo o contrato de retorno.
- **DIP:** application depende do protocolo `ProdutoRepositorio`, e
  `Estoque` depende do protocolo de observação, não de adaptadores concretos.

## UML e documentação

- [PlantUML atual](docs/uml/nexo_loja.puml) é a fonte de verdade do modelo.
- [Modelagem e decisões pendentes](docs/modelagem_classes_pendentes.md) detalha
  responsabilidades e regras que ainda dependem de validação da equipe.
- [Divisão sugerida](docs/uml/divisao-classes-dominio.md) registra uma proposta
  de responsabilidades; a apresentação aponta divergência entre essa tabela e
  o material-base da equipe.
- `docs/uml/diagrama-classes-nexo-loja.svg` foi preservado como renderização
  histórica e aponta visualmente para o PlantUML atual.

## Limites conhecidos

- O SQLite persiste somente categorias e produtos. Histórico de auditoria,
  estoque, vendas e pedidos ainda não são persistidos.
- A finalização em memória valida os saldos antes de registrar movimentos, mas
  a atomicidade entre várias linhas depende de uma futura transação de
  repositório.
- A CLI cobre apenas cadastro e listagem de produtos.
- Unicidade global do login e unicidade do código por loja/global ainda
  dependem da decisão da equipe e das restrições do repositório.
- A atribuição individual de tarefas deve ser confirmada: a divisão atual é
  marcada como sugestão e difere do material de apresentação.
