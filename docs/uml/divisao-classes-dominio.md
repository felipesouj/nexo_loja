# Nexo Loja — diagrama UML e divisão de classes

O modelo PlantUML atualizado e fonte de verdade está em [nexo_loja.puml](./nexo_loja.puml). As 14 classes de negócio que estavam planejadas já possuem implementação no pacote `domain/`; [modelagem_classes_pendentes.md](../modelagem_classes_pendentes.md) conserva a especificação e decisões ainda abertas. O arquivo [diagrama-classes-nexo-loja.svg](./diagrama-classes-nexo-loja.svg) é uma visualização histórica e aponta para o PlantUML vigente.

## Divisão sugerida das classes de domínio

Esta distribuição busca garantir que cada integrante implemente classes de domínio. O grupo pode ajustá-la, mantendo a participação de todos nas entidades e regras do sistema.

| Integrante | Classes atribuídas |
| --- | --- |
| José Felipe dos Santos Souza | Loja, Usuario, Administrador, Atendente, Cliente, Categoria, Fornecedor, FabricaPoliticaReposicao |
| Davi de Oliveira Araujo Gregorio | Produto, Estoque, MovimentacaoEstoque, NotificadorEstoque, EntidadeIdentificavel, AuditavelMixin, ServicoReposicao |
| Maria Luiza Gonçalves Siqueira | Venda, ItemVenda, PedidoReposicao, ItemPedidoReposicao, PoliticaReposicao, ReposicaoPorEstoqueMinimo, ReposicaoPorConsumoMedio |

Esta tabela permanece uma sugestão do documento original, não uma atribuição comprovada por arquivos ou commits. O material-base da apresentação informa quatro integrantes e propõe outra divisão, incluindo Diego. A equipe precisa harmonizar as duas propostas antes de atribuir contribuições individuais.

## Decisões visíveis no diagrama

- Usuario e PoliticaReposicao são abstrações; suas subclasses implementam permissões e cálculos distintos.
- Produto herda de EntidadeIdentificavel e AuditavelMixin, como prevê a proposta.
- Venda compõe ItemVenda; PedidoReposicao compõe ItemPedidoReposicao.
- Loja agrega Produto e Fornecedor, que mantêm identidade independente.
- ServicoReposicao usa a abstração de política; FabricaPoliticaReposicao cria a política selecionada.
- Estoque compõe o histórico de MovimentacaoEstoque e publica eventos ao contrato ObservadorEstoque; NotificadorEstoque implementa esse contrato.
- As multiplicidades que não estavam definidas explicitamente foram inferidas a partir dos fluxos e responsabilidades descritos na proposta.

## Escopo desta implementação

O código Python implementa as classes de domínio apresentadas no PlantUML. O catálogo tem caso de uso, adaptador SQLite e CLI. Estoque, vendas e reposição funcionam em memória; seus fluxos ainda não possuem persistência SQLite nem comandos dedicados na CLI. O diagrama diferencia implementações de abstrações, mixins e protocolos por estereótipos.

