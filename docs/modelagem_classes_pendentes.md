# Especificação das classes de domínio e decisões pendentes

Este documento complementa o diagrama PlantUML em [nexo_loja.puml](uml/nexo_loja.puml). As classes de domínio descritas abaixo já estão implementadas no pacote `domain/`; este arquivo preserva responsabilidades, contratos e regras para revisão da equipe. As decisões sem consenso aparecem ao final.

## Convenções do modelo

- `Produto.estoque_minimo` é o parâmetro de reposição; `Estoque` guarda saldo por par loja/produto. Isso evita duas fontes para o mesmo limite.
- Um `Estoque` pertence a exatamente uma loja e representa exatamente um produto. Uma mesma referência de produto pode aparecer no inventário de lojas diferentes.
- `Loja` agrega referências ao catálogo e a fornecedores, sem ser dona do ciclo de vida dessas entidades. Loja, usuários, produtos e fornecedores podem ter associações em mais de um estabelecimento.
- `Categoria` não mantém lista inversa de produtos. `Produto.categoria` é a fonte da associação, evitando sincronização duplicada.
- Vendas e pedidos de reposição são raízes de agregado: seus itens não têm ciclo de vida separado e preservam os dados comerciais acordados no momento da operação.
- Datas são instantes com fuso; valores monetários usam `Decimal`; quantidades de unidades são inteiros positivos.
- Regras de retenção, numeração fiscal, formatos de documento e integrações externas ainda dependem de validação do grupo.

## Estoque

**Responsabilidade:** manter o saldo de um produto em uma loja e ser o único ponto que aplica entradas e saídas de unidades. Não calcula preço nem decide quando comprar.

**Atributos:**
- `id: UUID` — identidade do registro do par produto/loja.
- `produto: Produto` — produto cujo saldo é acompanhado.
- `loja: Loja` — estabelecimento cujo inventário é acompanhado.
- `saldo: int` — unidades disponíveis; nunca negativo.
- `_observadores: list[ObservadorEstoque]` — assinantes privados, expostos somente pela propriedade `observadores` como tupla.

**Métodos:**
- `registrar_entrada(quantidade: int, motivo: str) -> MovimentacaoEstoque` — soma unidades após validação e cria registro imutável da operação.
- `registrar_estorno(quantidade: int, motivo: str) -> MovimentacaoEstoque` — repõe unidades como novo fato de correção.
- `registrar_saida(quantidade: int, motivo: str) -> MovimentacaoEstoque` — subtrai unidades somente se o saldo for suficiente.
- `consultar_saldo() -> int` — retorna o saldo corrente.
- `registrar_observador(observador: ObservadorEstoque) -> bool` / `remover_observador(observador) -> bool` — gerencia assinantes sem duplicar a mesma instância.
- `_aplicar_movimento(tipo, quantidade, motivo)` — atualiza saldo, anexa o fato imutável e publica a notificação; erros de observadores são registrados sem reverter o saldo.

**Relacionamentos:**
- `Produto 1 — 0..* Estoque` e `Loja 1 — 0..* Estoque`; cada estoque representa um par produto/loja. É associação, pois produto e loja têm identidade fora do estoque.
- `Estoque 1 *— 0..* MovimentacaoEstoque`; composição: cada movimento pertence a um único histórico de estoque.
- `Estoque ..> ObservadorEstoque`; dependência de publicação para aplicar Observer sem acoplar saldo a notificações.

**Regras de negócio:** saldo não pode ficar negativo; quantidade de entrada/saída deve ser positiva; movimentação registrada não deve ser editada; aplicação do saldo e append do movimento são realizados juntos pelo objeto. A atomicidade entre vários estoques e vendas concorrentes depende de futura transação de repositório. A entrega atual é síncrona; falhas de observadores são registradas e não revertem o saldo.

**Dependências:** `Produto`, `Loja`, `MovimentacaoEstoque` e contrato `ObservadorEstoque`. O domínio não depende de SQLite; a camada infrastructure ainda não persiste saldos nem transações de venda.

## MovimentacaoEstoque

**Responsabilidade:** representar um fato imutável de entrada, saída ou estorno, com os IDs das entidades relacionadas e o saldo resultante usado para auditoria e eventos.

**Atributos:**
- `id: UUID` — identifica o fato registrado.
- `estoque_id: UUID`, `produto_id: UUID` e `loja_id: UUID` — identificam o estoque e as entidades relacionadas sem manter referências mutáveis.
- `tipo: TipoMovimentacao` — enum de entrada, saída ou estorno.
- `quantidade: int` — magnitude positiva da movimentação.
- `ocorrido_em: datetime` — instante UTC do fato.
- `motivo: str` — origem funcional, como recebimento, venda ou cancelamento.
- `saldo_resultante: int` — saldo depois da operação, para consumidores do evento.

**Métodos:**
- A entidade é imutável após criação; não expõe método para editar ou apagar o fato.
- O construtor da dataclass valida IDs, tipo, quantidade, motivo, data com fuso e saldo resultante não negativo.

**Relacionamentos:**
- `Estoque 1 *— 0..* MovimentacaoEstoque`; composição do histórico.

**Regras de negócio:** entrada/saída é definida pelo tipo, enquanto quantidade sempre permanece positiva; correção ocorre por novo estorno, nunca por edição retroativa. Política de retenção e inclusão de usuário de origem ficam pendentes.

**Dependências:** UUID, `datetime`, `TipoMovimentacao` e IDs de `Produto`, `Loja` e `Estoque`.

## Tipos auxiliares implementados

Os enums e valores abaixo são usados pelas classes de domínio implementadas e aparecem no UML.

- `TipoMovimentacao`: `ENTRADA`, `SAIDA` e `ESTORNO`; magnitude sempre positiva. O motivo identifica a origem funcional; ainda não há vínculo estruturado com o movimento original.
- `EstadoVenda`: `RASCUNHO`, `FINALIZADA` e `CANCELADA`; rascunhos podem ser cancelados sem movimento e vendas finalizadas são estornadas ao cancelar.
- `EstadoPedido`: `RASCUNHO`, `ENVIADO`, `PARCIAL`, `RECEBIDO` e `CANCELADO`; o código aceita envio de rascunho não vazio, recebimento de pedido enviado/parcial e cancelamento exceto após recebido/cancelado.
- `ContextoReposicao`: valor imutável passado à estratégia com `consumo_medio_diario: Decimal | None` e `dias_cobertura: int | None`. A estratégia por estoque mínimo pode ignorá-lo; a janela e a origem dos dados de consumo ainda precisam ser validadas.

## Venda

**Responsabilidade:** representar uma operação comercial e coordenar seus itens e estado. O caso de uso da camada application verifica autorização e delega a finalização à venda.

**Atributos:**
- `id: UUID` — identidade da venda.
- `loja: Loja` — estabelecimento que registra a operação.
- `atendente: Atendente` — usuário responsável por registrar a venda.
- `cliente: Cliente | None` — cliente identificado, quando informado.
- `estado: EstadoVenda` — transições implementadas entre rascunho, finalizada e cancelada.
- `criada_em: datetime` — instante de abertura.
- `itens: tuple[ItemVenda, ...]` — visão somente para leitura; a lista interna é privada.
- `total: Decimal` — propriedade calculada a partir dos subtotais; não é armazenada separadamente.

**Métodos:**
- `adicionar_item(produto: Produto, quantidade: int) -> ItemVenda` — em rascunho, cria linha e captura o preço atual; quantidade deve ser positiva.
- `remover_item(item: ItemVenda) -> bool` — remove linha apenas em rascunho.
- `calcular_total() -> Decimal` — soma os subtotais sem aceitar alterações manuais no total.
- `finalizar(estoques: Mapping[UUID, Estoque]) -> tuple[MovimentacaoEstoque, ...]` — valida os saldos e registra as baixas; a operação é validada antes das mutações, mas ainda não tem transação persistente multiestoque.
- `cancelar(estoques: Mapping[UUID, Estoque] | None = None) -> tuple[MovimentacaoEstoque, ...]` — cancela rascunho ou registra estornos para venda finalizada; a venda cancelada não pode ser cancelada de novo.

**Relacionamentos:**
- `Venda 1 *— 0..* ItemVenda`; composição, permitindo rascunho vazio, mas finalização exige linhas.
- `Atendente 1 — 0..* Venda`; associação, cada venda registra um responsável.
- `Cliente 0..1 — 0..* Venda`; cliente é opcional na venda e pode ter histórico de várias.
- `Venda ..> Estoque`; dependência de aplicação para efetuar baixa/estorno.
- `Loja 1 — 0..* Venda`; cada venda pertence a uma loja.

**Regras de negócio:** preço unitário é snapshot para que mudança futura no catálogo não reescreva o histórico; o total é derivado. O método valida todos os saldos antes de registrar saídas. Atomicidade perante concorrência ou falha externa entre vários estoques exige uma transação de repositório ainda não existente. Descontos, impostos, pagamento parcial e emissão fiscal seguem pendentes.

**Dependências:** `ItemVenda`, `Produto`, `Atendente`, `Cliente`, `Loja`, `Estoque` e enum de estado. A entidade não conhece repositórios nem a camada application.

## ItemVenda

**Responsabilidade:** guardar uma linha comercial da venda e o preço praticado na operação.

**Atributos:**
- `produto: Produto` — item vendido; a referência não torna a linha proprietária do produto.
- `quantidade: int` — unidades vendidas, inteira e maior que zero.
- `preco_unitario: Decimal` — preço capturado ao incluir o produto na venda.

**Métodos:**
- `subtotal() -> Decimal` — multiplica quantidade pelo preço unitário registrado.
- O construtor valida quantidade e preço não negativos; cada linha é imutável e o agregado só permite incluí-la ou removê-la enquanto estiver em rascunho.

**Relacionamentos:**
- `Venda 1 *— 0..* ItemVenda`; composição da linha pelo agregado Venda.
- `Produto 1 — 0..* ItemVenda`; cada linha aponta para um produto e o produto pode aparecer em muitas vendas.

**Regras de negócio:** preço histórico não acompanha alteração posterior de Produto; subtotal usa `Decimal`; exclusão de venda finalizada não remove a linha histórica.

**Dependências:** `Produto` e `Decimal`.

## Cliente

**Responsabilidade:** manter identificação e contatos opcionais de quem compra, sem ser obrigatório para uma venda.

**Atributos:**
- `id: UUID` — identidade interna do cadastro.
- `nome: str` — nome de exibição obrigatório.
- `telefone: str | None` — contato opcional, armazenado sem impor formatação ainda não definida.
- `email: str | None` — contato opcional.

**Métodos:**
- `alterar_contato(telefone, email) -> None` — atualiza os contatos após validação de tipos.
- `alterar_nome(nome) -> None` — substitui o nome depois de validar texto não vazio.

**Relacionamentos:**
- `Cliente 0..1 — 0..* Venda`; uma venda pode não identificar cliente; um cliente pode estar em várias vendas.

**Regras de negócio:** cadastro de cliente não deve ser exigido para registrar venda; pedidos de exclusão/anonimização devem preservar os comprovantes conforme política legal a definir.

**Dependências:** UUID e consultas mediadas pela camada application.

## Fornecedor

**Responsabilidade:** representar parceiro comercial capaz de fornecer produtos à loja.

**Atributos:**
- `id: UUID` — identidade independente, compatível com `FornecedorAssociavel` já exposto por Loja.
- `nome: str` — nome de identificação obrigatório.
- `contato: str | None` — meio de contato opcional; quais campos adicionais guardar é decisão pendente.
- `catalogo: conjunto de Produto` — itens que o fornecedor declara oferecer; preço de compra e disponibilidade podem variar e não devem ser assumidos como preço de venda.

**Métodos:**
- `alterar_dados(nome, contato) -> None` — valida e atualiza dados básicos.
- `adicionar_produto(produto: Produto) -> bool` / `remover_produto(produto_id: UUID) -> bool` — gerencia referências ao catálogo fornecido.
- `consultar_catalogo() -> tuple[Produto, ...]` — expõe visão imutável do catálogo associado.

**Relacionamentos:**
- `Loja 0..* o— 0..* Fornecedor`; agregação/associação compartilhável: lojas podem manter fornecedores independentes.
- `Fornecedor 0..* — 0..* Produto`; o catálogo do fornecedor associa produtos existentes sem assumir preço ou disponibilidade de compra.
- `Fornecedor 1 — 0..* PedidoReposicao`; um pedido aponta para um fornecedor; fornecedor pode atender vários pedidos.
- `FornecedorAssociavel`; deve satisfazer o contrato estrutural de propriedade `id: UUID`.

**Regras de negócio:** produto ofertado não implica preço ou disponibilidade garantidos; confirmação de compra e condições comerciais são registradas no pedido. Unicidade por documento fiscal e dados legais precisam de validação da equipe.

**Dependências:** `Produto`, `PedidoReposicao` e contrato `FornecedorAssociavel`.

## PedidoReposicao

**Responsabilidade:** registrar uma solicitação de compra para um fornecedor e controlar o recebimento destinado ao estoque de uma loja.

**Atributos:**
- `id: UUID` — identidade do pedido.
- `loja: Loja` — destino do recebimento.
- `fornecedor: Fornecedor` — parceiro escolhido para o pedido inteiro.
- `estado: EstadoPedido` — controla rascunho, envio, recebimento parcial, recebimento completo ou cancelamento.
- `criado_em: datetime` — data UTC de criação.
- `itens: tuple[ItemPedidoReposicao, ...]` — visão somente para leitura das linhas compostas.

**Métodos:**
- `adicionar_item(produto, quantidade) -> ItemPedidoReposicao` — inclui linha positiva enquanto rascunho.
- `enviar() -> None` — impede envio sem linhas e congela fornecedor/quantidades solicitadas.
- `registrar_recebimento(item: ItemPedidoReposicao, quantidade: int, estoque: Estoque) -> tuple[MovimentacaoEstoque, ...]` — confere vínculo com pedido, loja, produto e quantidade pendente; gera uma entrada e atualiza o acumulado da linha.
- `cancelar() -> None` — cancela pedido em rascunho, enviado ou parcial; pedido recebido ou já cancelado não pode ser cancelado.

**Relacionamentos:**
- `PedidoReposicao 1 *— 0..* ItemPedidoReposicao`; composição, pedido rascunho pode estar vazio.
- `Fornecedor 1 — 0..* PedidoReposicao`; fornecedor único por pedido.
- `Loja 1 — 0..* PedidoReposicao`; cada pedido tem uma loja de destino.
- `PedidoReposicao ..> Estoque`; dependência usada durante recebimento.

**Regras de negócio:** recebimento parcial é aceito e não pode ultrapassar a quantidade solicitada. O estado muda para `PARCIAL` ou `RECEBIDO`; a atualização em memória não tem idempotência por evento nem transação persistente. Custos de compra, frete, impostos e prazo permanecem fora do escopo implementado.

**Dependências:** `Fornecedor`, `Loja`, `ItemPedidoReposicao`, `Estoque` e `MovimentacaoEstoque`.

## ItemPedidoReposicao

**Responsabilidade:** representar uma linha pedida e acompanhar o que já chegou.

**Atributos:**
- `produto: Produto` — mercadoria encomendada.
- `quantidade_solicitada: int` — unidades pedidas, maior que zero.
- `quantidade_recebida: int` — acumulado privado, iniciado em zero e atualizado somente pelo agregado após validar o recebimento.

**Métodos:**
- `_registrar_recebimento(quantidade: int) -> int` — método interno do agregado que soma parcela validada e retorna o saldo pendente.
- `quantidade_pendente() -> int` — retorna solicitada menos recebida.

**Relacionamentos:**
- `PedidoReposicao 1 *— 0..* ItemPedidoReposicao`; composição, a linha não existe sem pedido.
- `Produto 1 — 0..* ItemPedidoReposicao`; uma linha é para um produto.

**Regras de negócio:** produto e quantidade solicitada não mudam depois de enviado o pedido; o método do agregado atualiza o estoque e o contador em sequência. Como ainda não há persistência nem bloqueio concorrente, a operação não oferece transação atômica.

**Dependências:** `Produto` e agregado `PedidoReposicao`.

## PoliticaReposicao (abstrata)

**Responsabilidade:** definir contrato intercambiável para calcular sugestão de compra a partir de produto e saldo.

**Atributos:** não exige estado comum; configurações específicas pertencem às estratégias concretas.

**Métodos:**
- `calcular_quantidade(produto: Produto, estoque: Estoque, contexto: ContextoReposicao | None = None) -> int` — contrato abstrato; retorna quantidade sugerida não negativa sem alterar estoque nem criar pedido.

**Relacionamentos:**
- `ServicoReposicao 1 — 1 PoliticaReposicao`; associação por injeção, trocável sem alterar o serviço.
- `FabricaPoliticaReposicao ..> PoliticaReposicao`; dependência de criação para o contrato.

**Regras de negócio:** estratégia é pura quanto a escrita de estoque/pedido; deve retornar inteiro não negativo. Limites de arredondamento, estoque reservado e quantidade mínima por fornecedor precisam de decisão.

**Dependências:** `Produto`, `Estoque`, `ContextoReposicao` e Decimal para métricas de consumo.

## ReposicaoPorEstoqueMinimo

**Responsabilidade:** implementar estratégia que sugere unidades suficientes para alcançar o mínimo configurado no Produto.

**Atributos:** nenhum obrigatório; o limite fica em `Produto.estoque_minimo`.

**Métodos:**
- `calcular_quantidade(produto, estoque, contexto=None) -> int` — retorna `max(0, produto.estoque_minimo - estoque.saldo)`.

**Relacionamentos:** implementa PoliticaReposicao; lê Produto e Estoque sem modificá-los.

**Regras de negócio:** nunca sugere valor negativo. Definir se considerar reservas, pedidos abertos ou margem adicional permanece pendente.

**Dependências:** `Produto`, `Estoque` e abstração `PoliticaReposicao`.

## ReposicaoPorConsumoMedio

**Responsabilidade:** estimar necessidade futura usando consumo observado e uma janela de cobertura configurada.

**Atributos:**
- `janela_dias: int` — tamanho esperado da janela usada pela origem que calcula a média, maior que zero.
- `cobertura_dias: int` — dias que a sugestão deve cobrir, maior que zero.

**Métodos:**
- `calcular_quantidade(produto, estoque, contexto=None) -> int` — exige `contexto.consumo_medio_diario` e retorna `max(0, ceil(média_diária × dias_cobertura - saldo))`.

**Relacionamentos:** implementa `PoliticaReposicao`; recebe a média calculada em `ContextoReposicao` e não consulta vendas nem repositórios diretamente.

**Regras de negócio:** a estratégia usa a média já fornecida no contexto e arredonda para cima para unidades inteiras. A origem da média e o tratamento de devoluções, cancelamentos e ruptura permanecem decisões pendentes.

**Dependências:** abstração `PoliticaReposicao`, `Produto`, `Estoque` e `ContextoReposicao`.

## ServicoReposicao

**Responsabilidade:** aplicar a política escolhida às posições de estoque e produzir sugestões sem misturar cálculo de estratégia com persistência.

**Atributos:**
- `_politica: PoliticaReposicao` — estratégia injetada e exposta por propriedade somente para leitura.

**Métodos:**
- `sugerir_reposicao(estoques: tuple[Estoque, ...] | list[Estoque], dados_consumo: Mapping[UUID, ContextoReposicao] | None = None) -> tuple[tuple[Produto, int], ...]` — calcula apenas sugestões positivas e devolve resultado imutável.
- `trocar_politica(politica: PoliticaReposicao) -> None` — substitui estratégia depois de validar o contrato.

**Relacionamentos:** cada `ServicoReposicao` recebe uma `PoliticaReposicao`; a mesma política pode ser compartilhada por vários serviços. Os contextos de consumo já chegam calculados, sem consulta a repositórios.

**Regras de negócio:** serviço não realiza venda nem altera saldo; criação de pedido é etapa separada e exige fornecedor escolhido.

**Dependências:** `PoliticaReposicao`, `Produto`, `Estoque` e `ContextoReposicao`; não consulta application, SQLite nem vendas diretamente.

## FabricaPoliticaReposicao

**Responsabilidade:** construir a estratégia concreta correspondente a uma configuração validada.

**Atributos:** `_criadores`, mapa privado que começa com os criadores das duas políticas previstas.

**Métodos:**
- `registrar(tipo: str, criador: Callable) -> None` — adiciona uma chave e um construtor sem duplicar nome existente.
- `criar(tipo: str, configuracao: Mapping[str, object] | None = None) -> PoliticaReposicao` — valida identificador e parâmetros, instancia política registrada e falha claramente para tipo desconhecido.

**Relacionamentos:** dependência de criação para `PoliticaReposicao`; o serviço recebe a interface, não a fábrica. A fábrica permite criadores adicionais em tempo de configuração.

**Regras de negócio:** Factory centraliza seleção; ao incluir nova política, extensão deve ocorrer por registro/novo criador sem alterar os algoritmos existentes (OCP). Persistência do tipo de estratégia e migração de configuração precisam ser validadas.

**Dependências:** `ReposicaoPorEstoqueMinimo`, `ReposicaoPorConsumoMedio` e abstração `PoliticaReposicao`.

## NotificadorEstoque

**Responsabilidade:** reagir a movimentações observadas e formar um alerta quando o saldo cair abaixo do limite do produto.

**Atributos:** `_alertas`, lista interna de alertas emitidos, e `_entregar`, callback opcional injetado para encaminhamento.

**Métodos:**
- `ao_registrar_movimentacao(movimentacao: MovimentacaoEstoque, estoque: Estoque) -> None` — implementação de `ObservadorEstoque`; avalia o saldo e registra alerta se estiver abaixo do mínimo.
- `verificar_saldo_baixo(estoque: Estoque) -> bool` — compara saldo e mínimo do produto sem modificar inventário.

**Relacionamentos:** implementa `ObservadorEstoque`; recebe a movimentação e o estoque atualizado pelo publicador. Não é dono do movimento nem envia e-mail diretamente.

**Regras de negócio:** compara saldo pós-movimento com `Produto.estoque_minimo` e gera alerta em cada movimento observado que mantenha o saldo abaixo do limite; não há deduplicação. O callback opcional encaminha o alerta a uma função injetada, sem dependência direta de e-mail, CLI ou banco.

**Dependências:** contrato `ObservadorEstoque`, `MovimentacaoEstoque`, `Estoque` e callback opcional.

## Padrões e princípios presentes no código

- **Strategy:** `ServicoReposicao` depende de `PoliticaReposicao` e pode receber `ReposicaoPorEstoqueMinimo` ou `ReposicaoPorConsumoMedio`; novos cálculos podem ser adicionados sem alterar o fluxo do serviço.
- **Factory:** `FabricaPoliticaReposicao` valida configuração e instancia a implementação selecionada, mantendo a escolha fora da lógica de aplicação.
- **Observer:** `Estoque` publica movimentações pelo contrato `ObservadorEstoque`; `NotificadorEstoque` reage ao evento sem ser importado pelo estoque. A entrega não deve depender de CLI, e-mail ou banco.
- **SOLID:** o saldo pertence a Estoque, venda a Venda e permissão ao perfil; dependências das camadas application/infrastructure devem ser expressas por abstrações e repositórios, sem referências de domínio ao SQLite ou à apresentação.

## Contrato implementado: ObservadorEstoque

O protocolo estrutural está definido em `domain/estoque.py` e declara `ao_registrar_movimentacao(movimentacao: MovimentacaoEstoque, estoque: Estoque) -> None`. `Estoque` publica o fato depois de atualizar saldo e histórico; `NotificadorEstoque` implementa o contrato sem ser importado por `Estoque`. Exceções do observador são registradas e não revertem o movimento.

## Decisões pendentes para validação da equipe

1. Se todo produto vendável deve obrigatoriamente pertencer a uma categoria.
2. Se código de produto é único globalmente ou único por loja; a camada de repositório deverá aplicar a restrição escolhida.
3. Confirmar com a equipe se as transições de Venda e PedidoReposicao implementadas correspondem às regras de negócio desejadas.
4. Como tratar reservas, pedidos abertos, descontos, devoluções, impostos e arredondamento do consumo médio.
5. O código permite recebimento parcial e rejeita excesso; confirmar se essa regra atende ao processo real da equipe.
6. Se o atendente pode finalizar venda sem pagamento confirmado e se um administrador poderá registrar venda.
7. Quais contatos/documentos de Cliente e Fornecedor são necessários, além dos períodos de retenção e anonimização.
8. Definir o canal e a política de entrega/deduplicação dos alertas; a publicação de movimentos pelo Observer já está implementada.
