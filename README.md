<p align="center"><img src="docs/icone.png" alt="Ícone do UpaBuild" width="96" /></p>

# UpaBuild
**Painel de apoio para Path of Exile 2, em português, inglês ou espanhol, para deixar aberto na segunda tela.**

O UpaBuild lê a build que você salvou no Path of Building 2 (PoB2), calcula tudo com o próprio motor do PoB2 e
mostra, em português, o que melhorar: onde pôr o próximo ponto, qual peça trocar e por quê.
Projeto de fã, sem afiliação com a Grinding Gear Games.

### ⬇ Baixar agora

| | |
|---|---|
| **[UpaBuild.msi](https://github.com/eliel2107/UpaBuild/releases/latest/download/UpaBuild.msi)** | Instalador. É só dar dois cliques. |
| **[UpaBuild-Portable.zip](https://github.com/eliel2107/UpaBuild/releases/latest/download/UpaBuild-Portable.zip)** | Versão portátil. Descompacte e abra. |

Não precisa baixar o código nem montar nada: os dois arquivos já vêm prontos. Veja o [passo a passo](#passo-a-passo).

### ▶ Veja o vídeo (6 min)

<a href="https://youtu.be/YL426_ov7H4"><img alt="Vídeo do UpaBuild no YouTube: o que ele faz, como instalar e como importar a build" src="docs/video.jpg" width="100%" /></a>

O que ele faz, como instalar e como importar o seu personagem no Path of Building 2. [Assistir no YouTube](https://youtu.be/YL426_ov7H4).

<img alt="Tela Equipamento do UpaBuild" src="docs/equipamento.jpg" width="100%" />

## Índice

**Para usar**

- [Recursos](#recursos)
- [O que vem por aí](#o-que-vem-por-aí)
- [Requisitos](#requisitos)
- [Passo a passo](#passo-a-passo)
  - [Veja o que fazer agora](#5-veja-o-que-fazer-agora)
  - [Avalie um item que caiu](#6-avalie-um-item-que-caiu)
  - [Siga a build de alguém](#7-siga-a-build-de-alguém)
  - [Troque ou melhore as suas peças](#8-troque-ou-melhore-as-suas-peças)
  - [Crie a sua build](#9-crie-a-sua-build)
  - [Depois de jogar](#depois-de-jogar)
- [Atualização automática (opcional)](#atualização-automática-opcional)
- [Problemas comuns](#problemas-comuns)
- [Perguntas comuns](#perguntas-comuns)
- [Atualizar e desinstalar](#atualizar-e-desinstalar)
- [O que ele faz e não faz](#o-que-ele-faz-e-não-faz)

**Para quem quer ajudar**

- [Contribuir](#contribuir)
- [Desenvolver](#desenvolver)
  - [Gerar os downloads](#gerar-os-downloads)
- [Termos, privacidade e licenças](#termos-privacidade-e-licenças)

## Recursos

* **Início**: os problemas da build em ordem, o próximo ponto de passiva e o slot que mais rende na troca, já com o
  item recomendado para ele.
* **Seguir build**: traga a build de quem você acompanha (o arquivo do Mobalytics, ou o link ou código do Path of Building) e
  receba o passo a passo até ela, numa tela só e em abas. Em **Passos**, as passivas e as skills em ordem, cada uma com
  o desenho, o ganho medido no seu personagem, o que pesa contra e o caminho na árvore. Em **Equipamento do guia**, o
  set da etapa montado no boneco: clique numa peça para ver por que ela está na build, quanto cada mod rende para você,
  o que procurar no trade e o que usar no lugar. Os frascos e os patuás da etapa ficam embaixo, também com a busca no
  trade. Em **Skills e suportes**, o que você já tem e o que falta. Se a build
  vem por etapas, cada uma tem a sua lista.
* **Atributos**: os pontos fracos da build em ordem de urgência (resistências, mana, golpe máximo, força, destreza e
  inteligência, espírito) e o que resolve cada um, medido no PoB2: runas, passivas, suportes, as peças do guia e a outra
  mão. Cada sugestão avisa o que ela piora em outro lugar. Dá para medir parado ou em luta.
* **Criar build**: monte a sua própria build, sem seguir ninguém. Você escolhe a ideia (classe, arma, a skill de
  limpar mapa e a de chefe) e o painel explica o que faz essa skill crescer. Depois monta um roteiro por ato, com o
  próximo passo medido no motor do PoB2: suporte, passiva ou peça. Dá para voltar a um ato, trocar a skill no meio do
  caminho sem começar de novo, tirar um suporte e colar a peça que caiu no jogo para ver se ela entra no plano.
* **Evolução**: uma foto da build a cada ato, com o dano no mapa, o dano no chefe e a vida efetiva, para ver o quanto
  ela cresceu e o que mais pesou nisso. Também compara duas builds, uma mudança por vez, e no Seguir build mostra a
  distância até a etapa do guia.
* **Avaliar**: copiou um item no jogo? O painel diz se ele serve para a sua build, se vale vender ou se é para deixar,
  com o que muda no dano, na vida e nas resistências. Único, moeda, runa, essência,
  gema e tabuleta vêm com preço de referência; raro e azul abrem a busca de parecidos, com aviso quando o azul pode valer.
  O que você separar entra na lista "Pra vender", com a soma.
* **Criar em cima**, na tela Avaliar: diz se o item é boa base para craft, até onde os mods chegam, o custo de cada passo
  e se a venda paga. Para peça rara, leva o item e o craft escolhido (profanação, essência, presságios e outros) prontos
  para o simulador do [Craft of Exile](https://beta.craftofexile.com/?game=poe2).
* **Árvore**: a árvore de passivas com a arte do jogo e os textos em português. Sugere os melhores pontos a até
  5 de distância, mostra os pontos de cada set de armas em cores e os da ascendência. Seguindo uma build, você alterna entre a árvore
  do guia, desenhada como a sua e com os sets de armas dele nas mesmas cores, e a sua. **Comparar com a minha** mostra o
  que é igual, o que falta e o que sobra.
* **Equipamento**: o boneco com as suas peças, marcadas pelo ganho na troca. Clique numa peça para ver o que procurar no
  lugar dela, com o dano e a vida de antes e depois, e para simular ali mesmo um item que você achou. Vale também para os
  sets de armas II e III.
* **Melhorar o que uso**: na mesma tela, o que rende mais sem trocar nenhuma peça: runa de cada encaixe, passiva do
  amuleto com as três emoções líquidas da receita e joia dos engastes vazios. Você diz se quer dano, vida ou os dois e
  até quanto pagar; o painel mostra a ordem, o custo, o que cada uma faz e o que pesa contra.
* **Busca pronta no trade oficial**: marque os mods que o item precisa ter e o mínimo de cada um; a busca abre no seu
  navegador já preenchida, só com o que você consegue equipar e, se quiser, na moeda e até o preço que você
  escolher.
* **Personagem**: as medidas da build em cards (resistências, vida, golpe máximo, armadura, mana, espírito, atributos e
  dano) e as skills com o desenho e os suportes equipados. Clicar num card mostra de quais peças ele vem; clicar numa
  skill mostra os suportes que mais aumentam o dano dela e quanto rende subir um nível. Você escolhe qual skill mede o
  dano do painel.
* **Bônus permanentes da campanha**: o que você já pegou entra nas contas; do que falta, o painel avisa a área e o que
  fazer. Vale para personagens trazidos pela atualização automática.
* **Modo campanha** (Atos 1 a 6): uma janelinha por cima do jogo com o próximo passo, o que ele dá e se dá para pular. Clique
  na seta para ver a área inteira, as gemas e o próximo ponto da build que você segue. Arraste
  para onde quiser na tela e escolha a transparência em Ajustes. Vem desligada: ligue em Ajustes. O jogo precisa estar em
  janela, com ou sem borda.
* **Sessão**: áreas, mortes e níveis lidos do log do jogo, e a cotação das moedas.
* **Do seu jeito**: idioma (português, inglês ou espanhol), quatro perfis de cores, a atualização automática e a tecla
  do atalho ficam em Ajustes.
* **Leve**: com você no jogo, o painel fica parado e quase não usa processador.

Mods de item, bases, gemas e passivas aparecem no idioma escolhido (em português ou espanhol, com os textos do próprio
jogo; em inglês, como no PoB2), mesmo com o jogo em outro idioma. A tela Avaliar lê o item copiado nos três idiomas.

*English and Spanish: open **Ajustes** (Settings) at the bottom of the left menu and pick the language. / Inglés y
español: abre **Ajustes** al final del menú de la izquierda y elige el idioma.*

## O que vem por aí

Na lista: medir o ganho de joias, frascos e patuás no Seguir build, e escudo, foco e aljava no roteiro do Criar build.

## Requisitos

- Windows 10 ou 11 de 64 bits.
- WebView2, que já vem no Windows 11 e na maioria dos Windows 10. Sem ele, o painel abre pelo Edge ou pelo Chrome.
- **[Path of Building 2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest)**, de onde vem a sua build.
- Internet, para cotações, imagens e traduções.

Os downloads ficam no [topo desta página](#-baixar-agora) e na página
[Releases](https://github.com/eliel2107/UpaBuild/releases/latest); os links baixam sempre a versão mais recente. Os
arquivos não têm assinatura digital, então o Windows pode mostrar "O Windows protegeu o computador". Se você baixou
desta página, clique em **Mais informações** e depois em **Executar assim mesmo**.

## Passo a passo

<img alt="Passo 1: baixe o instalador" src="docs/passo-1.svg" width="100%" />

Baixe o [UpaBuild.msi](https://github.com/eliel2107/UpaBuild/releases/latest/download/UpaBuild.msi). Se preferir não instalar nada, baixe o
[UpaBuild-Portable.zip](https://github.com/eliel2107/UpaBuild/releases/latest/download/UpaBuild-Portable.zip), descompacte e pule para o passo 3.

<img alt="Passo 2: instale" src="docs/passo-2.svg" width="100%" />

Dê dois cliques no arquivo. Se o Windows mostrar a tela azul "O Windows protegeu o computador", clique em
**Mais informações** e depois em **Executar assim mesmo**. A instalação leva alguns segundos e não pede administrador.

<img alt="Passo 3: salve a sua build no Path of Building 2" src="docs/passo-3.svg" width="100%" />

Você entra na sua conta só no [Path of Building 2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest). Instale e abra o PoB2,
vá em **Import/Export Build**, clique em **Authorize** (só na primeira vez), escolha o personagem, clique em
**Import** e salve com **Ctrl+S**.

<img alt="Passo 4: abra o UpaBuild" src="docs/passo-4.svg" width="100%" />

Abra o **UpaBuild** pelo menu Iniciar (na portátil, o `UpaBuild.exe`). Leia o aviso da primeira vez e clique em
**Li e entendi**. A build que você salvou já aparece.

Prefere outro idioma? Em **Ajustes**, no fim do menu da esquerda, escolha **Português**, **English** ou **Español**.
O painel recarrega no idioma escolhido. Na primeira vez ele usa o idioma do Windows.

### 5. Veja o que fazer agora

<img alt="Tela Início" src="docs/agora.jpg" width="100%" />

A tela **Início** abre com a resposta: o que fazer primeiro. Se você tem ponto de passiva parado, ela mostra onde pôr;
senão, a peça que mais rende trocar. Embaixo ficam as resistências, a vida, o espírito e o dano, e a lista do que
está errado na build. Na primeira vez, cada tela leva alguns segundos para medir; depois fica guardado enquanto o
painel está aberto.

### 6. Avalie um item que caiu

<img alt="Tela Avaliar com um anel único" src="docs/avaliar.jpg" width="100%" />

1. Abra a tela **Avaliar** no painel.
2. No jogo, passe o mouse no item e aperte **Ctrl+C**. A resposta aparece na segunda tela, sem você sair do jogo. Com o
   painel em outra tela, aperte **Ctrl+D** em seguida.
3. O painel diz **Usa**, **Vende** ou **Deixa**, com o que muda no dano, na vida e nas resistências e quanto cada mod
   rende. Único, moeda, runa, essência, gema e tabuleta vêm com o preço de referência; raro e azul abrem a busca de
   parecidos no trade.
4. Vai vender? Clique em **Pôr em Pra vender**: a soma aparece no rodapé, para saber quanto dá para gastar no próximo
   upgrade.
5. Quer criar em cima? Abra a aba **Criar em cima**: ela diz se a base compensa, quanto custa cada passo e leva o item
   pronto para o simulador. Copie com **Ctrl+Alt+C** para o painel saber o que é prefixo e o que é sufixo.

Item do site de trade também vale: copie o texto e cole no campo da tela. A tecla só funciona com o jogo na frente;
troque ou desligue em **Ajustes**.

### 7. Siga a build de alguém

<img alt="Tela Seguir build: as etapas no topo, os passos à esquerda e o caminho de uma passiva na árvore" src="docs/seguir.jpg" width="100%" />

1. Abra **Seguir build** e clique em **Adicionar outra build**.
2. Traga a build de um destes jeitos:
   - **Mobalytics**: na página da build, clique em **Download Build File**. O painel acha o arquivo nos seus downloads;
     é só clicar em **Adicionar esta build**. É o jeito mais completo: costuma vir do ato 1 ao fim de jogo.
   - **Link**: cole o endereço da build no pobb.in, no Maxroll, no pob.codes ou no poe2db.
   - **Código**: no poe.ninja ou no Path of Building, copie o código da build e cole no mesmo campo.
3. O painel vê a classe e liga a build ao seu personagem. Escolha a etapa (ato, mapas, fim de jogo) na faixa de cima.
4. Em **Passos** ficam as passivas e as skills em ordem, cada uma com o ganho medido no **seu** personagem. Clique num
   passo para ver por que ele é bom, o que pesa contra e o caminho na árvore. Fez no jogo? Clique em **Já pus no jogo**.
5. Em **Equipamento do guia** aparece o set da etapa montado no boneco. As peças marcadas com **copiar** melhoram a sua
   build hoje; as apagadas, não. Clique numa peça, num frasco ou num patuá para ver o que procurar e abrir a busca no
   trade.
6. **Ver na árvore** mostra a árvore do guia com os sets de armas em cores. Para voltar, use **Voltar ao Seguir build**.

| | |
|---|---|
| <img alt="Equipamento do guia no boneco, com o detalhe de uma peça" src="docs/seguir-equipamento.jpg" /> | <img alt="Árvore do guia com os sets de armas I, II e III em cores" src="docs/arvore-guia.jpg" /> |
| **Equipamento do guia**: o set da etapa e o porquê de cada peça | **Árvore do guia**: set I em vermelho, II em verde e III em azul |

Se quem fez a build guardou só a versão final, vem uma etapa só, e a tela avisa. Em **Minhas builds** você guarda
várias, dá o nome que quiser e escolhe qual personagem segue qual, sem perder o que já marcou. O painel só baixa a build
do link que você colar; as páginas do Mobalytics e do poe.ninja ele só abre no seu navegador.

### 8. Troque ou melhore as suas peças

Na tela **Equipamento** (a imagem do topo desta página), clique numa peça: o painel mostra o que procurar no lugar
dela, com o dano e a vida de antes e depois. Marque os mods que o item precisa ter e clique em **Buscar**: o trade
oficial abre no seu navegador já preenchido, se quiser com teto de preço e moeda. Achou um? Cole o texto do item no
campo **Achou um no trade?** e veja quanto ele rende antes de comprar.

<img alt="Melhorar o que uso, na tela Equipamento" src="docs/melhorar.jpg" width="100%" />

Em **Melhorar o que uso**, na mesma tela, ficam as melhorias sem trocar nenhuma peça: a runa de cada encaixe, a
passiva do amuleto e as joias. Escolha se quer mais dano, mais vida ou os dois e quanto quer gastar; os números nas
peças são a ordem do que rende mais. Pôs no jogo? Clique em **Já pus no jogo**.

### 9. Crie a sua build

1. Abra **Criar build** e escolha a classe, a arma e o ato em que você está.
2. Marque uma skill para **Mapa** e uma para **Chefe** (pode ser a mesma) e clique em **Começar**.
3. **A aula** mostra de onde vem o dano da skill, o que faz ela crescer, o que parece bom e não rende e qual
   ascendência combina.
4. **Roteiro**: em cada ato, os passos medidos na build (suportes, passivas, arma e peças). Fez no jogo? Marque aqui e
   o painel refaz as contas. Caiu uma peça? Copie com Ctrl+C e cole no campo das peças.
5. Terminou o ato? Clique em **Ir para o ato seguinte**: o painel guarda uma foto da build, e **Evolução** mostra o que
   ela ganhou e de onde veio cada parte.

O Path of Building ainda não calcula tudo das skills novas: quando um tipo de dano dá zero na skill, a tela avisa
para comparar no jogo antes de descartar. **Salvar para o PoB2** grava a build num arquivo novo, sem mexer nas suas.

### 10. Árvore, personagem e atributos

| | |
|---|---|
| <img alt="Tela Árvore" src="docs/arvore.jpg" /> | <img alt="Tela Personagem" src="docs/personagem.jpg" /> |
| **Árvore**: onde pôr os próximos pontos. Pôs no jogo? Marque no painel | **Personagem**: as medidas em cards, as skills com os suportes e os bônus da campanha |

Na tela **Personagem**, clique num card do topo para ver de quais peças vem aquela medida, ou numa skill para ver os
suportes dela. Em **Bônus da campanha**, marque os bônus permanentes que você já pegou: o site do jogo não os informa,
e sem eles as resistências e o espírito aparecem mais baixos que no jogo.

A tela **Atributos** junta os pontos fracos da build, do mais urgente ao menos. Clique num deles para ver o que
resolve, separado em abas (runas, passivas, suportes, peças do guia), com o que cada opção muda e o que ela piora.

<img alt="Tela Atributos: os pontos fracos à esquerda e o que resolve as resistências à direita" src="docs/atributos.jpg" width="100%" />

### Depois de jogar

Para o painel acompanhar o seu personagem, saia para a tela de seleção de personagem (é quando o jogo manda os dados
novos ao site) e escolha um dos dois jeitos:

- **À mão**: no PoB2, clique em **Import** de novo e salve. O UpaBuild percebe a mudança sozinho.
- **Sozinho**: ligue a atualização automática, explicada a seguir.

## Versões novas

O menu mostra a versão em uso e se ela está em dia. Clique ali para procurar na hora e para
ver o registro das atualizações já feitas.

Quando sai uma versão, aparece um botão pequeno acima de **Ajustes**, com o que mudou. Clique nele e em **Atualizar**: o
UpaBuild baixa o instalador e confere o arquivo. Depois você escolhe **Fechar e instalar** ou **Instalar quando eu
fechar**. Suas builds, marcações e ajustes continuam.

Na versão portátil, o botão leva ao download: descompacte a nova e copie a pasta `meus-dados` da antiga para dentro dela.
Não quer o aviso? Desligue em **Ajustes**, em "Versões do UpaBuild". Quem está na 1.7.1 ou antes precisa baixar mais uma
vez à mão.

## Atualização automática (opcional)

Com ela, você não importa nem salva nada no PoB2: o UpaBuild traz os seus personagens e mantém a build em dia.

> **Leia antes de ligar.** A opção vem desligada porque usa o login que você fez no PoB2, e a GGG deu essa permissão ao
> PoB2, não ao UpaBuild. O login não sai do seu computador, a não ser para o próprio site do Path of Exile, mas o risco
> para a conta é seu. Veja os [termos](TERMOS.md) e a [privacidade](PRIVACIDADE.md).

<img alt="Passo A: autorize a conta no PoB2" src="docs/auto-a.svg" width="100%" />

Abra o [Path of Building 2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest), clique em
**Import/Export Build** (canto de cima, à esquerda) e depois em **Authorize with Path of Exile**. O navegador abre:
entre na sua conta e aprove. Pode fechar o PoB2 em seguida. Se você já autorizou antes, pule este passo.

<img alt="Passo B: ligue no UpaBuild" src="docs/auto-b.svg" width="100%" />

No menu do UpaBuild, embaixo, abra **Ajustes** e clique em **Ler o aviso e ligar**. Marque que leu e clique em **Ligar**.
Se a conta ainda não estiver autorizada, o UpaBuild mostra onde clicar no PoB2 e segue sozinho assim que você autorizar.

<img alt="Passo C: os personagens chegam sozinhos" src="docs/auto-c.svg" width="100%" />

Em alguns segundos chegam o personagem da vez e os outros da mesma liga. Daí em diante:

- o UpaBuild verifica ao abrir, quando você volta para a janela dele e a cada 15 minutos em que você jogou;
  **Atualizar agora** verifica na hora;
- ele acompanha o personagem aberto no painel: troque no menu e a atualização vai junto. Em "A do personagem do jogo",
  vale o último visto no log;
- as builds que você salvou no PoB2 não são alteradas: a automática aparece com "(automática)" no nome;
- quando o personagem muda, as passivas marcadas à mão na árvore são apagadas, porque os pontos novos já vêm do jogo;
- o botão **Ajustes** mostra se ela está ligada ou com problema;
- para parar, abra **Ajustes** e clique em **Desligar**.

## Problemas comuns

O painel procura sozinho a pasta de builds do PoB2 (em Documentos, inclusive no OneDrive) e o `Client.txt` do jogo
(em todas as bibliotecas da Steam). Se não achar, crie o arquivo `%LOCALAPPDATA%\UpaBuild\config.json`
(na portátil, `meus-dados\config.json`) só com as linhas de que precisar, e abra o painel de novo:

```json
{
  "builds": "D:\\Documentos\\Path of Building (PoE2)\\Builds",
  "client_txt": "E:\\Steam\\steamapps\\common\\Path of Exile 2\\logs\\Client.txt",
  "liga": "Conquerors of Wraeclast"
}
```

As barras são duplas mesmo. Troque `liga` quando começar uma liga nova: ela vale para o trade e para as cotações.

| Problema | O que fazer |
|---|---|
| "Nenhuma build encontrada" | Salve uma build no PoB2, ou confira o caminho `builds` acima |
| O painel não abre | Veja `%LOCALAPPDATA%\UpaBuild\painel.log` |
| A tela Sessão está vazia | Confira o caminho do `client_txt` acima |
| Os números não batem com o jogo | Importe o personagem de novo no PoB2 e salve. O jogo só manda o equipamento novo ao site depois que você sai para a seleção de personagem |
| Resistências mais baixas que no jogo | Na tela Personagem, marque os bônus permanentes da campanha que você já pegou: o site do jogo não os informa |
| Itens ou gemas sem imagem | As imagens vêm da internet. As de itens ficam guardadas depois da primeira vez |
| "O acesso à conta venceu e o PoB2 está aberto" | Feche o PoB2 e clique em **Atualizar agora** |
| "O login do PoB2 venceu" | No PoB2, vá em Import/Export Build e clique em **Authorize** de novo |
| O item copiado no jogo não aparece | Confira em **Ajustes** se o atalho está ligado. Se outro programa já usa a tecla, escolha outra |
| A tela Avaliar avisa que não leu um mod | Copie o item de novo com **Ctrl+C** no jogo. Se o aviso continuar, [abra uma issue](https://github.com/eliel2107/UpaBuild/issues) com o texto copiado e o idioma do jogo |
| Pontos livres errados na árvore | A conta é uma estimativa: acerte com os botões − e + |

## Perguntas comuns

**Posso ser banido por usar?** De fábrica, o UpaBuild só lê arquivos e monta links; não toca no jogo nem na conta.
Mesmo assim, a GGG não garante nada sobre ferramentas de terceiros, e o uso é por sua conta. A atualização automática,
se você ligar, é um uso que a GGG não autorizou. Veja os [termos](TERMOS.md).

**De onde vêm as recomendações?** De cálculo, não de opinião: o motor do PoB2 testa cada mod, gema ou passiva na
sua build e mede o dano e a vida efetiva antes e depois.

**De onde vêm os preços?** Os de únicos, moedas, runas, essências, gemas e tabuletas vêm do poe.ninja, num arquivo que
o repositório do UpaBuild atualiza de hora em hora. Servem de referência, não de garantia: quando pouca gente negocia o
item, o painel avisa. Raro, azul e pedra-guia não têm preço de referência: o painel abre a busca de parecidos no trade e
você anota quanto viu.

**Ele compra ou procura itens sozinho?** Não. Ele monta a busca e abre o site oficial; quem vê os itens e decide é você.

**Meu jogo está em inglês e quero o painel em português (ou o contrário). Funciona?** Sim. O idioma do painel não
depende do idioma do jogo: a tela Avaliar lê o item copiado em português, inglês ou espanhol, e mostra os textos no
idioma escolhido em **Ajustes**.

**Funciona com qualquer classe?** Foi feito para qualquer build que o PoB2 abra. Até aqui foi testado com Duelista,
Feiticeira e Druida.

## Atualizar e desinstalar

- **Atualizar**: feche o painel e rode o `UpaBuild.msi` novo. Os seus dados continuam. Na portátil, copie a pasta
  `meus-dados` para a pasta nova.
- **Desinstalar**: Configurações do Windows, Aplicativos, UpaBuild. Para apagar também as marcas da árvore
  e as imagens guardadas, remova a pasta `%LOCALAPPDATA%\UpaBuild`. As builds do PoB2 não são tocadas.

## O que ele faz e não faz

- Não lê a memória do jogo, não injeta nada e não aperta teclas. Lê arquivos (builds e `Client.txt`) e, com o jogo na frente,
  o item que você copiou.
- A janelinha do modo campanha só mostra informação: sabe onde você está pelo `Client.txt`, e os passos é você que marca.
- Não consulta o trade: monta o link da busca e abre no seu navegador.
- Não usa o login da sua conta, a menos que você ligue a atualização automática, que vem desligada.
- O servidor do painel só responde no seu próprio computador.
- Pesa pouco durante o jogo: quando a janela do painel não está em foco, as animações param e ele quase não usa
  processador. O motor do PoB2 sai da memória depois de 3 minutos sem uso e volta sozinho (uns 4 segundos) quando precisa.

## Contribuir

Ideias, avisos de erro e código são bem-vindos. Veja [como contribuir](CONTRIBUTING.md).

## Desenvolver

Precisa de Python 3.12, Node.js e Git. Como o projeto é organizado está em [docs/ARQUITETURA.md](docs/ARQUITETURA.md).

```powershell
git clone --depth 1 --branch v0.26.0 https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2 motor/pob2
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
cd frontend; npm ci; npm run build; cd ..
.\iniciar.ps1
```

- **Testes**: `cd backend; .venv\Scripts\python -m pytest`. Os do motor precisam de uma build de Feiticeira na
  pasta do PoB2, com o nome do arquivo em `POE2CC_BUILD_TESTE`; sem ela são pulados.
- **Verificador de código**: `backend\.venv\Scripts\python -m ruff check backend`.
- **Tela**: `npm run build` em `frontend` também confere os tipos.

### Gerar os downloads

```powershell
.\empacotar\gerar.ps1
```

Os dois arquivos saem em `empacotar\saida`. Para lançar uma versão nova, mude o número em `VERSAO` e anote as
mudanças em `CHANGELOG.md` antes.

## Termos, privacidade e licenças

- [Termos de uso](TERMOS.md): projeto de fã, sem garantia, uso por sua conta e risco.
- [Privacidade](PRIVACIDADE.md): o programa roda no seu computador e o autor não recebe nenhum dado seu.
- [Licença MIT](LICENSE) para o código do UpaBuild.
- [Avisos de terceiros](AVISOS.md): o Path of Building 2 é MIT; os textos e artes do jogo são da Grinding Gear Games;
  o conteúdo do poe2db.tw é de uso não comercial.
