# Como o UpaBuild é organizado

O UpaBuild é um programa local com duas partes: um servidor em Python, que lê os arquivos e faz as contas, e uma tela
em React, que o servidor entrega para uma janela do Edge ou do Chrome em modo aplicativo. Nada roda fora do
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
| `frontend/src` | A tela: `App.tsx` (telas e blocos), `Arvore.tsx` (árvore em canvas), `Fundo.tsx` (fundo em galeria), `estilo.css` |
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
| `motor.py` | Roda o código do PoB2 numa thread própria e expõe as medições |
| `busca.py` | Testa cada mod no motor, monta o item recomendado e o link do trade |
| `trade.py` | Link de busca simples, usado quando o motor não está disponível |
| `arvore.py` | Árvore de passivas: pontos livres, sugestões e marcas do jogador |
| `registro.py` | Lê o `Client.txt` aos poucos (nível, áreas, mortes); ignora o chat |
| `economia.py` | Cotações do poe.ninja, com cache |
| `conta.py` | Atualização automática pela conta, opcional e desligada de fábrica |
| `campanha.py` | Bônus permanentes da campanha: onde ficam, o que o jogador já pegou e a entrada deles na build importada |
| `traducao.py` | Textos em português de mods, gemas e itens |
| `colar.py` | Item copiado do jogo (português ou inglês) no texto que o PoB2 lê |
| `icones.py` | Imagens dos itens, baixadas uma vez e guardadas |
| `main.py` | A API e a entrega da tela |

## O motor

`motor.py` carrega o Path of Building 2 sem interface, com LuaJIT (biblioteca `lupa`), e chama as funções de cálculo
dele. O código do PoB2 não é alterado. Como o estado do Lua não pode ser usado por duas threads, todo pedido entra
numa fila atendida por uma thread só. Depois de 3 minutos sem pedidos o motor é solto da memória e volta no pedido
seguinte.

As recomendações seguem sempre a mesma ideia: aplicar uma mudança (um mod, uma gema, um ponto de passiva), pedir ao
PoB2 que recalcule e comparar dano por segundo e vida efetiva com a build de hoje.

## Onde os dados ficam

O que o programa grava vai para `config.ESTADO`: `%LOCALAPPDATA%\UpaBuild` no programa instalado, `meus-dados` na
versão portátil e `estado/` ao rodar pelo código-fonte. As builds do jogador
no PoB2 nunca são alteradas. A única escrita fora dessa pasta é a renovação do login, descrita abaixo.

## Atualização automática

`conta.py` vem desligado. Ligado, uma thread verifica o personagem ao abrir o programa e a cada 30 minutos, se o log do
jogo mudou. Na primeira conexão traz também os outros personagens da mesma liga. Se falta autorizar a
conta no PoB2, a tela mostra o guia e a thread olha a data do `Settings.xml` a cada 4 segundos, sem falar com o site.
A build só é refeita se itens, skills, joias, passivas, classe ou nível mudaram, e vai para
`importadas/<Personagem> (automática).xml` na pasta de dados. O acesso vencido é renovado e gravado no `Settings.xml` do
PoB2, por arquivo temporário e nunca com o PoB2 aberto, porque a renovação invalida o login anterior. Os testes usam um
site de mentira: nunca ponha login ou personagem de verdade neles.

## Regras que não mudam

- Só ler arquivos (builds e `Client.txt`). Sem memória do jogo, sem injeção, sem automação de teclas ou cliques.
- O `Settings.xml` do PoB2, que guarda o login da conta, só é aberto por `conta.py`, e só com a atualização automática
  ligada pelo jogador. Login nunca aparece em tela, registro, erro ou arquivo do programa.
- Não consultar o trade: só montar o link.
- O servidor só responde ao próprio computador.
- Todo recurso que leia um arquivo novo ou mande dado para fora precisa entrar em `PRIVACIDADE.md`.
