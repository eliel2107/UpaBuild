# Como o UpaBuild é organizado

O UpaBuild é um programa local com duas partes: um servidor em Python, que lê os arquivos e faz as contas, e uma tela
em React, que o servidor entrega para uma janela própria (WebView2; sem ele, o Edge ou o Chrome em modo aplicativo). Nada roda fora do
computador do jogador.

```
Path of Building 2 ──salva──▶ Builds\*.xml ─┐
Jogo ────────────escreve──▶ Client.txt ────┤
                                            ▼
                         servidor (FastAPI, 127.0.0.1:8420)
                           │  motor do PoB2 (LuaJIT, via lupa)
                           ▼
                         tela (React) numa janela de aplicativo
```

## Pastas

| Pasta | O que tem |
|---|---|
| `backend/app` | O servidor. Um módulo por assunto (tabela abaixo) |
| `backend/painel.py` | Entrada do programa instalado: sobe o servidor e abre a janela |
| `backend/tests` | Testes (`pytest`) |
| `frontend/src` | A tela, um arquivo por assunto (tabela abaixo) |
| `dados` | Dados do jogo em JSON e as traduções. Ver `dados/LEIA-ME.md` |
| `ferramentas` | Scripts que geram os arquivos de `dados` |
| `motor/shim` | Substituto mínimo de um módulo nativo do PoB2 |
| `motor/pob2` | Cópia do Path of Building 2. Não fica no repositório: é baixada na preparação |
| `empacotar` | Geração do instalador e da versão portátil |

## Módulos do servidor

| Módulo | Faz |
|---|---|
| `config.py` | Caminhos e opções: acha a pasta de builds e o `Client.txt`, lê `config.json` |
| `pob.py` | Lê o XML de build do PoB2 (itens, skills, números salvos) |
| `mods.py` | Reconhece os mods dos itens e seus tiers |
| `diagnostico.py` | Problemas da build e nota de cada slot |
| `motor.py` | Roda o código do PoB2 numa thread própria e expõe as medições. Nas skills que o PoB2 mostra por golpe, o dano vira por segundo e soma o dano ao longo do tempo |
| `busca.py` | Testa cada mod no motor, monta o item recomendado e o link do trade |
| `trade.py` | Link de busca simples, usado quando o motor não está disponível |
| `arvore.py` | Árvore de passivas: pontos livres, sugestões e marcas do jogador |
| `registro.py` | Lê o `Client.txt` aos poucos (nível, áreas, mortes); ignora o chat |
| `economia.py` | Cotações e preços, lidos do arquivo de preços da liga |
| `conta.py` | Atualização automática pela conta, opcional e desligada de fábrica |
| `campanha.py` | Bônus permanentes da campanha: onde ficam, o que o jogador já pegou e a entrada deles na build importada |
| `idioma.py` | Idioma do pedido (cookie `idioma`: pt, en ou es) e `t()`, que traduz as mensagens pelos dicionários de `dados/idiomas/` |
| `traducao.py` | Textos do jogo no idioma do painel: mods, gemas e itens em português ou espanhol; em inglês, o original |
| `colar.py` | Item copiado do jogo (português, espanhol ou inglês) no texto que o PoB2 lê |
| `avaliar.py` | Simula o item na build e decide entre usar, vender e deixar |
| `crafting.py` | Criar em cima: se a base serve, até onde os mods chegam, os crafts que cabem e o link do simulador |
| `avulsos.py` | Reconhece o item que não se equipa (moeda, runa, gema, pedra-guia, tabuleta) |
| `melhorar.py` | Runas, passiva do amuleto e joias: o que rende mais sem trocar nenhuma peça |
| `criar.py` | Criar build: a build do jogador ato por ato, cada passo (passiva, suporte, arma, peça, skill) medido no motor |
| `pecas.py` | Peças comuns sugeridas no roteiro do Criar build, e a peça colada do jogo |
| `evolucao.py` | Uma foto da build por ato e a comparação entre duas fotos, uma mudança por vez |
| `criar_rotas.py` | Rotas `/api/criar` e `/api/evolucao` |
| `versao.py` | Versão nova do programa: aviso, download conferido e instalação depois de fechar |
| `venda.py` | Lista "Pra vender" |
| `atalho.py` | Tecla que avalia o item copiado, só com o jogo na frente |
| `partes.py` | A rota da campanha: as áreas dos seis atos, com os passos de cada uma e o que eles dão |
| `rota.py` | Modo campanha: o progresso pelo log, para onde ir depois e o que a build pede agora |
| `sobreposta.py` | A janelinha do modo campanha, por cima do jogo e sem tirar o foco dele |
| `guia_leitura.py` | Lê a build a seguir: arquivo do Mobalytics, código do PoB2 (colado ou pelo link de pobb.in, Maxroll, pob.codes e poe2db) e busca nos downloads |
| `guia.py` | Compara a build seguida com a do jogador e monta os passos |
| `atributos.py` | Os pontos fracos da build (resistências, mana, golpe máximo, atributos, espírito) e o que resolve cada um |
| `principal.py` | Skill que mede o dano, quando o jogador escolhe outra |
| `janela.py` | A janela do programa, desenhada pelo WebView2 do Windows (pywebview) |
| `barra.py` | Sem o WebView2, a janela é do Edge ou Chrome: apresenta-a ao Windows como UpaBuild na barra de tarefas |
| `icones.py` | Imagens dos itens, baixadas uma vez e guardadas |
| `main.py` | A API e a entrega da tela |

## Arquivos da tela

| Arquivo | Faz |
|---|---|
| `App.tsx` | A casca: escolhe a build, troca de tela e ouve os avisos do servidor |
| `Agora.tsx`, `Seguir.tsx`, `Avaliar.tsx`, `Atributos.tsx`, `Arvore.tsx`, `Equipamento.tsx`, `Personagem.tsx`, `Sessao.tsx` | Uma tela cada |
| `Campanha.tsx`, `Faixa.tsx` | Bônus da campanha, na tela Personagem, e a faixa de medidas da tela Início |
| `MiniArvore.tsx` | O desenho de uma passiva e o recorte da árvore com o caminho de um passo, usados no Seguir build |
| `Simulacao.tsx` | Campo de colar e tabelas de antes e depois, usados em Avaliar e Equipamento |
| `CriarEmCima.tsx` | A aba "Criar em cima" da tela Avaliar |
| `Melhorar.tsx` | "Melhorar o que uso", a segunda parte da tela Equipamento |
| `busca.tsx` | Item recomendado, orçamento e montagem da busca |
| `Menu.tsx` | Menu da esquerda e avisos legais |
| `Janelinha.tsx` | O que a janelinha do modo campanha mostra (a mesma página, com `?janelinha`) |
| `Ajustes.tsx`, `Conta.tsx` | Perfis de cores, tecla do atalho e a atualização automática, numa janela só |
| `Criar.tsx`, `Evolucao.tsx`, `criar.css` | Criar build e Evolução por ato (esta também numa aba do Seguir build) |
| `extras.tsx` | Telas que entram no menu depois de outra (Criar build, depois de Seguir build) |
| `base.tsx`, `tipos.ts`, `telas.ts`, `lugares.ts` | Peças pequenas, tipos da API, lista de telas e lugar de cada peça no boneco |
| `Fundo.tsx` | Fundo em galeria |
| `estilo.css` | Todo o estilo; cores e temas ficam no topo |

## O motor

`motor.py` carrega o Path of Building 2 sem interface, com LuaJIT (biblioteca `lupa`), e chama as funções de cálculo
dele. O código do PoB2 não é alterado. Como o estado do Lua não pode ser usado por duas threads, todo pedido entra
numa fila atendida por uma thread só. Depois de 3 minutos sem pedidos o motor é solto da memória e volta no pedido
seguinte.

As recomendações seguem sempre a mesma ideia: aplicar uma mudança (um mod, uma gema, um ponto de passiva), pedir ao
PoB2 que recalcule e comparar dano por segundo e vida efetiva com a build de hoje.

## Melhorar o que uso

`melhorar.py` mede três coisas, uma por vez: cada runa que cabe na peça (sem encaixe, mede com um aberto e soma o Orbe do
Artífice ao custo), cada passiva que as emoções líquidas põem no amuleto e cada mod de joia no primeiro engaste vazio da
árvore. Entre as que cabem no teto e chegam a 85% do melhor ganho, vale a mais barata; o que tira mais de 1% do outro
lado, ou está sem preço, aparece só como opção. "Tudo junto" equipa todas numa cópia e recalcula a build.

- As receitas do amuleto ficam em `dados/emocoes.json` (`ferramentas/baixar_emocoes.py`), porque a árvore do PoB2 0.26.0
  veio sem elas. Refaça a cada liga.
- "Já pus no jogo" fica em `estado/melhorias.json` e some quando a build é salva de novo.
- Os avisos de "O que pesa contra" saem do texto do mod em inglês (`contra`).

## Criar em cima

`crafting.py` acha o prefixo ou sufixo de cada linha do item em `dados/mods_item.json`; no Ctrl+Alt+C o próprio jogo diz o
lado. "Forte" é o mod entre os três melhores tiers que saem na base. O painel não calcula chances: monta o link do Craft
of Exile com o item em inglês, no formato detalhado do jogo, e os códigos do craft (`method`) e dos presságios (`omens`).
Os códigos são do site: se ele mudar, o item ainda abre, mas sem o craft marcado. Os mods garantidos pelas essências ficam
em `dados/essencias.json` (`ferramentas/extrair_dados_pob2.py`).

## Avaliar item

O veredito soma o ganho de dano e o de vida efetiva, em %. A partir de +3 o item serve; se ele derruba uma resistência
elemental abaixo do limite, ou falta nível ou atributo, o painel manda arrumar antes. Se não serve, vale vender a partir
do preço que o jogador definiu (5 Exalted de fábrica). Raro não tem preço de referência: o painel abre a busca de
parecidos. Azul e branco só pedem isso com um mod entre os dois melhores da base, ou base do topo com nível de item 75
ou mais. Preço com pouca negociação (menos de 5 Divine, ou de 5 anúncios) nunca vira "Vende": manda conferir.

O modo campanha (`rota.py`) aplica no progresso guardado em `estado/rota.json` os eventos do `Client.txt` que ainda não
viu. A mesma área pode ser duas partes (Grelwood na ida e na volta): vale a última já liberada pelas áreas visitadas. O
log não conta missão feita, então os passos quem marca é o jogador. As marcações guardam a posição da parte em
`partes.py`: parte nova entra no fim, ou as marcações trocam de lugar. Parte `livre` não tem ordem certa (ilhas do Ato
4, desvios): passar por ela não dá por feito o que vem antes, e a saída vira a primeira que falta. `sobreposta.py` cria
a janela com o jogo fora da frente, porque nascer pode tirar o foco, e a esconde levando-a para fora da tela, porque o
WebView2 não desenha janela oculta. O arrasto começa na página
(`pegar`, `soltar`) e quem segue o mouse é `_arrastar`; o lugar fica guardado pela distância às bordas mais próximas do
jogo. Ela vem desligada, só existe com a janela própria do programa e fecha junto com ela.

`atalho.py` registra a tecla no Windows só enquanto a janela do jogo está na frente e a devolve quando ela sai. A cada
toque lê a área de transferência uma vez e avisa a tela por `/api/log/fluxo`. Com a tela
Avaliar aberta (`/api/atalho/tela`, conexão que cai quando ela fecha), a cópia feita no jogo já basta: o contador de
cópias do Windows diz quando ler. Nenhuma tecla é enviada ao jogo.

## Preços

O poe.ninja pede que programas instalados não consultem a API dele direto. Por isso `.github/workflows/precos.yml` roda
`ferramentas/gerar_precos.py` de hora em hora e publica um arquivo por liga no ramo `precos`, que tem sempre um commit
só. O programa lê esse arquivo e, a cada 15 minutos de uso, pergunta se ele mudou. Sem resposta, vale o último lido; a
data que aparece na tela é a do arquivo.

- Liga nova: acrescente o nome em `LIGAS`, no gerador, e troque a liga em `config.py`.
- Mudou o formato do arquivo: aumente `versao` no gerador e `FORMATO` em `economia.py`. Programas antigos passam a
  avisar que não conseguem ler.
- Para testar sem o GitHub: gere numa pasta e aponte `POE2CC_PRECOS` (ou `precos` no `config.json`) para ela.

## Versão nova

`versao.py` pergunta à API do GitHub qual é a última versão, ao abrir e a cada 6 horas. Baixa só com um clique, do
endereço de downloads do projeto, e só usa o arquivo se o tamanho e o SHA-256 forem os que a API informa; confere de novo
antes de instalar. Quem instala é um roteiro que espera o programa fechar, roda o `.msi` com barra de progresso e, se for
o caso, abre o UpaBuild outra vez. A portátil tem só o aviso e o link. Pelo código-fonte (`MODO = "codigo"`) nada disso
roda.

Ao publicar uma versão:

- a tag é `v1.2.3` e os arquivos se chamam `UpaBuild.msi`, `UpaBuild-Setup.exe` e `UpaBuild-Portable.zip`. Sem eles não há
  aviso. O `Setup.exe` é o `.msi` embalado: as versões até a 1.8.2 só sabem se atualizar por ele;
- `gerar.ps1` examina os três com o Defender e para se algum for acusado. Não mude o `Setup.exe` depois de pronto: a troca
  do ícone fez o Defender apagar o da 1.8.2;
- o aviso mostra a lista que vem depois de `## O que mudou`, em português. Para inglês e espanhol, inclua também
  `## What changed` e `## Qué cambió`; sem elas, vai a lista em português.

## Seguir build

`guia_leitura.py` aceita dois formatos e devolve o mesmo modelo: etapas, cada uma com passivas, skills e itens. O `.zip`
(ou `.build`) é o arquivo que o próprio jogo usa no planejador, com passivas e gemas pelo código interno; o código do
PoB2 é XML comprimido, e cada árvore dele vira uma etapa. Os dois são dado de fora: há limite de tamanho antes e depois
de descomprimir, nada é extraído para o disco e XML com DOCTYPE é recusado.

Do arquivo vêm também as armas do set II (`itens2`) e os sets de armas das passivas. O arquivo só marca os sets I e II;
numa build com o terceiro set, os pontos dele são os que aparecem só no fim da lista, depois da ascendência, e podem
vir incompletos.

`guia.py` troca os códigos pelos dados do motor e guarda as builds em `guias.json`, junto de quem
segue cada uma. O vínculo é com o personagem, e não com o arquivo (a build do PoB2 e a automática dividem o mesmo), e os
passos feitos são de cada par personagem e build. Build nova é ligada sozinha se só um personagem é da classe dela. A conta usa uma cópia
da build do jogador com a skill do guia como principal; `motor.testar` aplica passivas e uma peça nela sem recarregar.
Vira passo o que soma pelo menos 2% (dano mais vida efetiva) sem derrubar demais nenhum dos dois; o resto das peças vai
para "o que não copiar". O porquê de um item sai de compará-lo com ele mesmo sem cada mod, e os substitutos são os
únicos do mesmo tipo que o jogador já pode usar, até 1 Divine. Os pontos dos sets II e III aparecem sem ganho porque a
conta usa o set I. Cada etapa é medida quando é aberta e fica em memória até a build, as marcas ou o guia mudarem.

Etapas fora de ordem (a versão final guardada antes das de upar) são ordenadas pelo número de passivas. Quando a
ascendência do guia não é a do personagem, a árvore dele não a traz: `guia.py` a manda à parte (`outra_ascendencia`),
com os notáveis de cada etapa, para a tela dizer qual escolher.

Link colado: `guia_leitura.ler_link_ou_codigo` baixa só o código, dos mesmos endereços que o PoB2 usa (pobb.in, Maxroll,
pob.codes e poe2db), um link por vez e só quando o jogador cola; não segue desvio para outro site e tem o mesmo limite
de tamanho. O poe.ninja e o Mobalytics não são lidos: a tela pede o código ou o arquivo, e só abre essas páginas no
navegador (lista fechada em `main.py`).

## Criar build e Evolução

`criar.py` guarda cada build em criação em `criar/<id>.json` (ideia, escolhas, anotações) e refaz dela um XML do PoB2
na mesma pasta, que a árvore e as outras medições abrem como se fosse uma build da pasta do PoB2
(`main._arquivo_da_build`). A build tem duas skills, uma para limpar mapa e uma para chefe, e cada passo é medido nas
duas, com arma comum para a conta mostrar a skill e não a peça. As builds do jogador no PoB2 não são alteradas: "Salvar
para o PoB2" grava um arquivo novo.

`evolucao.py` tira uma foto (cópia do XML) por ato e personagem em `evolucao/`, numa pasta com o nome do personagem
embaralhado (hash), e compara duas fotos pondo uma mudança por vez na antiga (nível, peças, suportes, passivas). Cada
ganho vale em cima do anterior. Limites do PoB2 que a tela avisa: em algumas skills o veneno fica fora do dano total, e
alguns tipos de dano (corpo a corpo, projétil, armadilha) não são aplicados nas skills novas, o que dá zero falso.

O motor atende um pedido por vez: uma medição lenta numa tela segura a fila das outras.

## Idiomas

O texto de origem é o português e é a própria chave dos dicionários. Na tela, `frontend/src/idioma.ts` tem `tr()`
(dicionários em `frontend/src/idiomas/en.json` e `es.json`); no servidor, `backend/app/idioma.py` tem `t()`
(dicionários em `dados/idiomas/`). A escolha fica em `localStorage["idioma"]` e num cookie, que o servidor lê a cada
pedido; trocar recarrega a janela. Sem escolha, vale o idioma do Windows. Os textos fixos dos módulos (bônus da
campanha, nomes de atributo) são trocados na resposta inteira (`traduzir_textos`), e o que é medido e guardado em
memória leva o idioma na chave. Textos do jogo: `dados/traducao_<idioma>.json` e `dados/arvore_<idioma>.json`, gerados
por `ferramentas/baixar_traducoes_pt.py [es]` e `ferramentas/baixar_arvore_pt.py 1.0 [es]`; o que vem do poe2db.tw
fica guardado por idioma na pasta de estado. Texto novo na tela: envolver em `tr()` e pôr a tradução nos dois
dicionários; o que fica sem tradução aparece em português.

## Onde os dados ficam

O que o programa grava vai para `config.ESTADO`: `%LOCALAPPDATA%\UpaBuild` no programa instalado, `meus-dados` na
versão portátil e `estado/` ao rodar pelo código-fonte. As builds do jogador
no PoB2 nunca são alteradas. A única escrita fora dessa pasta é a renovação do login, descrita abaixo.

## Atualização automática

`conta.py` vem desligado. Ligado, uma thread verifica o personagem ao abrir o programa, quando a janela volta a ter foco
(com folga de 5 minutos) e a cada 15 minutos, sempre só se o log do jogo mudou. O personagem é o da build aberta no menu. Na primeira conexão traz também os outros personagens da mesma liga. Se falta autorizar a
conta no PoB2, a tela mostra o guia e a thread olha a data do `Settings.xml` a cada 4 segundos, sem falar com o site.
A build só é refeita se itens, skills, joias, passivas, classe ou nível mudaram, e vai para
`importadas/<Personagem> (automática).xml` na pasta de dados. O acesso vencido é renovado e gravado no `Settings.xml` do
PoB2, por arquivo temporário e nunca com o PoB2 aberto, porque a renovação invalida o login anterior. Os testes usam um
site de mentira: nunca ponha login ou personagem de verdade neles.

## Regras que não mudam

- Só ler arquivos (builds e `Client.txt`) e, a pedido do jogador, o item copiado. Sem memória do jogo, sem injeção, sem automação de teclas ou cliques.
- O `Settings.xml` do PoB2, que guarda o login da conta, só é aberto por `conta.py`, e só com a atualização automática
  ligada pelo jogador. Login nunca aparece em tela, registro, erro ou arquivo do programa.
- Não consultar o trade: só montar o link.
- O servidor só responde ao próprio computador.
- Todo recurso que leia um arquivo novo ou mande dado para fora precisa entrar em `PRIVACIDADE.md`.
