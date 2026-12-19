# UpaBuild
## Painel de apoio para Path of Exile 2, em português, para deixar aberto na segunda tela

Ele lê a sua build do Path of Building 2 (PoB2), calcula tudo com o próprio motor do PoB2 e mostra o que melhorar.
Projeto de fã, sem afiliação com a Grinding Gear Games.

<p float="middle">
  <img alt="Tela Equipamento" src="docs/equipamento.jpg" width="48%" />
  <img alt="Tela Árvore" src="docs/arvore.jpg" width="48%" />
</p>

## Download

Vá à página [Releases](https://github.com/eliel2107/UpaBuild/releases/latest) e baixe o instalador ou a versão portátil:

| Arquivo | Para quem |
|---|---|
| `UpaBuild-Setup.exe` | Instala e cria o atalho no menu Iniciar. Não pede administrador. |
| `UpaBuild-Portable.zip` | Não instala nada: descompacte e abra o `UpaBuild.exe`. |

Você também precisa do **[Path of Building 2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest)**, de onde vem a sua build.

Requisitos: Windows 10 ou 11 de 64 bits, Edge ou Chrome, e internet para cotações e imagens.

Os arquivos não têm assinatura digital, então o Windows pode mostrar "O Windows protegeu o computador". Se você
baixou desta página, clique em **Mais informações** e depois em **Executar assim mesmo**.

## Recursos

* **Agora**: os problemas da build, o próximo ponto de passiva e o slot que mais rende na troca.
* **Árvore**: a árvore de passivas, com sugestão de onde pôr os pontos, sets de armas e ascendência.
* **Equipamento**: o item recomendado para cada slot (e para os sets II e III), com o dano de antes e depois, e a
  busca pronta no trade oficial, com limite de preço.
* **Personagem**: skills, suportes equipados e os suportes que mais aumentam o dano.
* **Sessão**: áreas, mortes e níveis lidos do log do jogo, e a cotação das moedas.

## Primeiro uso

1. Instale o [Path of Building 2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest) e abra.
2. No PoB2, vá em **Import/Export Build**, autorize a sua conta, importe o personagem e salve a build.
3. Abra o UpaBuild: a build salva já aparece.

Para atualizar depois de jogar, importe de novo no PoB2 e salve: o UpaBuild percebe a mudança sozinho.
O UpaBuild não usa o login da sua conta; a importação é sempre feita no PoB2.

A primeira medição de cada build leva alguns segundos por tela; depois fica guardada enquanto o painel está aberto.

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
| O painel não abre | Veja `%LOCALAPPDATA%\UpaBuild\painel.log` |
| A tela Sessão está vazia | Confira o caminho do `client_txt` acima |

## Atualizar e desinstalar

- **Atualizar**: feche o painel e rode o `Setup.exe` novo. Os seus dados continuam. Na portátil, copie a pasta
  `meus-dados` para a pasta nova.
- **Desinstalar**: Configurações do Windows, Aplicativos, UpaBuild. Para apagar também as marcas da árvore
  e as imagens guardadas, remova a pasta `%LOCALAPPDATA%\UpaBuild`. As builds do PoB2 não são tocadas.

## O que ele faz e não faz

- Não lê a memória do jogo, não injeta nada e não aperta teclas. Só lê arquivos (builds e `Client.txt`).
- Não consulta o trade: monta o link da busca e abre no seu navegador.
- Não usa o login da sua conta: nunca abre o `Settings.xml` do PoB2, onde ele fica guardado.
- O servidor do painel só responde no seu próprio computador.
- Pesa pouco durante o jogo: quando a janela do painel não está em foco, as animações param e ele quase não usa
  processador. O motor do PoB2 sai da memória depois de 3 minutos sem uso e volta sozinho (uns 4 segundos) quando precisa.

## Desenvolver

Precisa de Python 3.12, Node.js e Git.

```powershell
git clone --depth 1 --branch v0.26.0 https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2 motor/pob2
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
cd frontend; npm ci; npm run build; cd ..
.\iniciar.ps1
```

Testes: `cd backend; .venv\Scripts\python -m pytest`. Os do motor precisam de uma build de Feiticeira na pasta do PoB2,
com o nome do arquivo em `POE2CC_BUILD_TESTE`; sem ela são pulados.

### Gerar os downloads

```powershell
.\empacotar\gerar.ps1
```

Os dois arquivos saem em `empacotar\saida`. Para lançar uma versão nova, mude o número em `VERSAO` antes.

## Termos, privacidade e licenças

- [Termos de uso](TERMOS.md): projeto de fã, sem garantia, uso por sua conta e risco.
- [Privacidade](PRIVACIDADE.md): o programa roda no seu computador e o autor não recebe nenhum dado seu.
- [Licença MIT](LICENSE) para o código do UpaBuild.
- [Avisos de terceiros](AVISOS.md): o Path of Building 2 é MIT; os textos e artes do jogo são da Grinding Gear Games;
  o conteúdo do poe2db.tw é de uso não comercial.
