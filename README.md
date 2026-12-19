<p align="center"><img src="docs/icone.png" alt="Ícone do UpaBuild" width="96" /></p>

# UpaBuild
## Painel de apoio para Path of Exile 2, em português, para deixar aberto na segunda tela

O UpaBuild lê a build que você salvou no Path of Building 2 (PoB2), calcula tudo com o próprio motor do PoB2 e
mostra, em português, o que melhorar: onde pôr o próximo ponto, qual peça trocar e por quê.
Projeto de fã, sem afiliação com a Grinding Gear Games.

### ⬇ Baixar agora

| | |
|---|---|
| **[UpaBuild-Setup.exe](https://github.com/eliel2107/UpaBuild/releases/latest/download/UpaBuild-Setup.exe)** | Instalador. É só dar dois cliques. |
| **[UpaBuild-Portable.zip](https://github.com/eliel2107/UpaBuild/releases/latest/download/UpaBuild-Portable.zip)** | Versão portátil. Descompacte e abra. |

Não precisa baixar o código nem montar nada: os dois arquivos já vêm prontos. Veja o [passo a passo](#passo-a-passo).

<img alt="Tela Equipamento do UpaBuild" src="docs/equipamento.jpg" width="100%" />

## Download

Os arquivos prontos ficam na página [Releases](https://github.com/eliel2107/UpaBuild/releases/latest), no lado
direito da página do projeto. Os links abaixo baixam sempre a versão mais recente:

| Arquivo | Para quem |
|---|---|
| [`UpaBuild-Setup.exe`](https://github.com/eliel2107/UpaBuild/releases/latest/download/UpaBuild-Setup.exe) | Instala e cria o atalho no menu Iniciar. Não pede administrador. |
| [`UpaBuild-Portable.zip`](https://github.com/eliel2107/UpaBuild/releases/latest/download/UpaBuild-Portable.zip) | Não instala nada: descompacte e abra o `UpaBuild.exe`. |

Você também precisa do **[Path of Building 2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest)**, de onde vem a sua build.

Requisitos: Windows 10 ou 11 de 64 bits, Edge ou Chrome, e internet para cotações e imagens.

Os arquivos não têm assinatura digital, então o Windows pode mostrar "O Windows protegeu o computador". Se você
baixou desta página, clique em **Mais informações** e depois em **Executar assim mesmo**.

## Recursos

* **Agora**: os problemas da build em ordem, o próximo ponto de passiva e o slot que mais rende na troca, já com o
  item recomendado para ele.
* **Árvore**: a árvore de passivas com a arte do jogo e os textos em português. Sugere os melhores pontos a até
  5 de distância, mostra os pontos de cada set de armas em cores e os da ascendência.
* **Equipamento**: o boneco com as suas peças e uma tabela ordenada pelo ganho na troca. Para cada slot, e para os
  sets de armas II e III, o item recomendado: três prefixos e três sufixos, com o dano e a vida de antes e depois.
* **Busca pronta no trade oficial**: abre no seu navegador com os mods recomendados e, se você quiser, com teto de
  preço em Exalted, Chaos ou Divine.
* **Personagem**: resistências, atributos, skills com os suportes equipados e os suportes que mais aumentam o dano.
  Clicar numa medida mostra de quais peças ela vem.
* **Sessão**: áreas, mortes e níveis lidos do log do jogo, e a cotação das moedas.
* **Leve**: com você no jogo, o painel fica parado e quase não usa processador.

Mods de item, bases, gemas e passivas aparecem em português, mesmo com o jogo em inglês.

## Passo a passo

<img alt="Passo 1: baixe o instalador" src="docs/passo-1.svg" width="100%" />

Baixe o [UpaBuild-Setup.exe](https://github.com/eliel2107/UpaBuild/releases/latest/download/UpaBuild-Setup.exe). Se preferir não instalar nada, baixe o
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

### 5. Leia o painel

<img alt="Tela Agora" src="docs/agora.jpg" width="100%" />

A tela **Agora** resume o que fazer primeiro: os problemas da build, o próximo ponto de passiva e a peça que mais
rende trocar. Na primeira vez, cada tela leva alguns segundos para medir; depois fica guardado enquanto o painel
está aberto.

| | |
|---|---|
| <img alt="Tela Árvore" src="docs/arvore.jpg" /> | <img alt="Tela Personagem" src="docs/personagem.jpg" /> |
| **Árvore**: onde pôr os próximos pontos | **Personagem**: skills, suportes e resistências |

### Depois de jogar

Há dois jeitos de o painel acompanhar o seu personagem. Nos dois, saia antes para a tela de seleção de personagem: é
quando o jogo manda os dados novos ao site.

- **À mão**: no PoB2, clique em **Import** de novo e salve. O UpaBuild percebe a mudança sozinho.
- **Sozinho**: no menu do UpaBuild, clique em **Atualização automática**, leia o aviso e ligue. No PoB2 você só
  precisa autorizar a conta uma vez (o UpaBuild mostra onde clicar): não precisa importar nem salvar nada lá. Ele traz
  os seus personagens da liga e depois verifica o que você acompanha, ao abrir e a cada 30 minutos em que você jogou,
  sem mexer nas suas builds do PoB2.

> **Antes de ligar a atualização automática.** Ela vem desligada porque usa o login que você fez no PoB2, e a GGG deu
> essa permissão ao PoB2, não ao UpaBuild. O login não sai do seu computador, a não ser para o próprio site do Path of
> Exile, mas o risco para a conta é seu. Veja os [termos](TERMOS.md) e a [privacidade](PRIVACIDADE.md).

## Se algo não for encontrado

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
| Itens ou gemas sem imagem | As imagens vêm da internet. As de itens ficam guardadas depois da primeira vez |
| "O acesso à conta venceu e o PoB2 está aberto" | Feche o PoB2 e clique em **Atualizar agora** |
| "O login do PoB2 venceu" | No PoB2, vá em Import/Export Build e clique em **Authorize** de novo |
| Pontos livres errados na árvore | A conta é uma estimativa: acerte com os botões − e + |

## Perguntas comuns

**Posso ser banido por usar?** De fábrica, o UpaBuild só lê arquivos e monta links; não toca no jogo nem na conta.
Mesmo assim, a GGG não garante nada sobre ferramentas de terceiros, e o uso é por sua conta. A atualização automática,
se você ligar, é um uso que a GGG não autorizou. Veja os [termos](TERMOS.md).

**De onde vêm as recomendações?** De cálculo, não de opinião: o motor do PoB2 testa cada mod, gema ou passiva na
sua build e mede o dano e a vida efetiva antes e depois.

**Ele compra ou procura itens sozinho?** Não. Ele monta a busca e abre o site oficial; quem vê os itens e decide é você.

**Funciona com qualquer classe?** Foi feito para qualquer build que o PoB2 abra. Até aqui foi testado com Duelista,
Feiticeira e Druida.

## Atualizar e desinstalar

- **Atualizar**: feche o painel e rode o `Setup.exe` novo. Os seus dados continuam. Na portátil, copie a pasta
  `meus-dados` para a pasta nova.
- **Desinstalar**: Configurações do Windows, Aplicativos, UpaBuild. Para apagar também as marcas da árvore
  e as imagens guardadas, remova a pasta `%LOCALAPPDATA%\UpaBuild`. As builds do PoB2 não são tocadas.

## O que ele faz e não faz

- Não lê a memória do jogo, não injeta nada e não aperta teclas. Só lê arquivos (builds e `Client.txt`).
- Não consulta o trade: monta o link da busca e abre no seu navegador.
- Não usa o login da sua conta, a menos que você ligue a atualização automática, que vem desligada.
- O servidor do painel só responde no seu próprio computador.
- Pesa pouco durante o jogo: quando a janela do painel não está em foco, as animações param e ele quase não usa
  processador. O motor do PoB2 sai da memória depois de 3 minutos sem uso e volta sozinho (uns 4 segundos) quando precisa.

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
