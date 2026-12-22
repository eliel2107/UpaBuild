import { useEffect, useRef, useState } from "react";
import type { BuildListada, Log, Painel } from "./tipos";
import { classe, dataHora } from "./formato";
import { LinkTrade, PAGINA_DO_PROJETO, buscar } from "./base";
import { pontosTexto } from "./Arvore";
import { Ajustes } from "./Ajustes";
import { TELAS, type Tela } from "./telas";
import { BotaoDaVersao, CaixaDaVersao, useVersao } from "./Versao";
import { tr } from "./idioma";

export type AbrirBuild = (arquivo: string, avisarConta?: boolean) => void;

/** Avisos legais. Abre sozinho na primeira vez; depois, pelo botão no menu. */
export function Sobre() {
  const caixa = useRef<HTMLDialogElement>(null);
  const [versao, setVersao] = useState("");
  const [primeira, setPrimeira] = useState(() => localStorage.getItem("avisos-lidos") !== "1");
  useEffect(() => {
    buscar<{ versao: string }>("/api/saude").then((s) => setVersao(s.versao)).catch(() => {});
    if (primeira) caixa.current?.showModal();
  }, []);
  const fechar = () => { localStorage.setItem("avisos-lidos", "1"); setPrimeira(false); caixa.current?.close(); };
  return (
    <>
      <button className="sobre-botao" onClick={() => caixa.current?.showModal()}>{tr("Sobre e privacidade")}</button>
      <dialog ref={caixa} className="dialogo" aria-labelledby="titulo-sobre" onCancel={fechar}>
        <header>
          <h2 id="titulo-sobre">{primeira ? tr("Antes de usar") : tr("Sobre o UpaBuild")}</h2>
          {!primeira && <button className="fechar" aria-label={tr("Fechar")} onClick={fechar}>✕</button>}
        </header>
        <ul className="avisos-legais">
          <li><b>{tr("Projeto de fã.")}</b> {tr("Sem afiliação com a Grinding Gear Games nem aprovação dela.")}</li>
          <li><b>{tr("Por sua conta e risco.")}</b> {tr("O programa vem sem garantia. As recomendações são estimativas do Path of Building 2 e podem estar erradas: confira antes de gastar pontos ou moedas.")}</li>
          <li><b>{tr("Não mexe no jogo.")}</b> {tr("Lê as builds do PoB2 e o Client.txt. Não lê a memória do jogo, não aperta teclas.")}</li>
          <li><b>{tr("O atalho lê o que você copiou.")}</b> {tr("Só com o jogo na frente, quando você aperta a tecla ou, com a tela Avaliar aberta, a cada Ctrl+C. O que não for item é descartado na hora. Dá para trocar a tecla ou desligar em Ajustes.")}</li>
          <li><b>{tr("Procura builds nos seus downloads.")}</b> {tr("Só com a tela Seguir build aberta, na hora de adicionar uma build: olha os arquivos .zip e .build dos últimos dois dias. Nada é enviado. Se você colar o link de uma build (pobb.in, Maxroll, pob.codes ou poe2db), o programa baixa só essa build do site.")}</li>
          <li><b>{tr("Sua conta só se você quiser.")}</b> {tr("O UpaBuild não usa o login da sua conta, a menos que você ligue a atualização automática em Ajustes, que vem desligada.")}</li>
          <li><b>{tr("Seus dados ficam com você.")}</b> {tr("Nada é enviado ao autor. Para cotações, imagens, traduções e versões novas, o programa consulta o GitHub (arquivo de preços da liga e página do projeto) e o poe2db.tw, com o nome dos itens e das gemas. O preço do item que você avalia é procurado aqui, na lista inteira da liga.")}</li>
        </ul>
        <p className="regra">
          {tr("Os textos completos (termos de uso, privacidade, licença MIT e avisos de terceiros) estão na pasta do programa e na")} <LinkTrade href={PAGINA_DO_PROJETO}>{tr("página do projeto")}</LinkTrade>.{versao && tr(" Versão {0}.", versao)}
        </p>
        <button className="botao solido" onClick={fechar}>{primeira ? tr("Li e entendi") : tr("Fechar")}</button>
      </dialog>
    </>
  );
}

export function Lado({ painel, builds, escolha, abrirBuild, log, tela, irPara, livres, aVender, fracos }: {
  painel: Painel | null; builds: BuildListada[]; escolha: string; abrirBuild: AbrirBuild; log: Log | null;
  tela: Tela; irPara: (t: Tela) => void; livres: number; aVender: number; fracos: number;
}) {
  const recente = log?.escrito_em ? Date.now() - new Date(log.escrito_em).getTime() < 180_000 : false;
  const jogando = recente && !log?.sessao.encerrada;
  const b = painel?.build;
  // A build salva no PoB2 fica parada; a do mesmo nome com "(automática)" é a que a conta mantém em dia
  const irma = builds.find((x) => x.arquivo.toLowerCase() === escolha.replace(/\.xml$/i, " (automática).xml").toLowerCase() && x.modificado > (b?.modificado ?? ""))?.arquivo;
  const daVersao = useVersao();
  const [versaoAberta, abrirVersao] = useState(false);
  // No celular o menu rola de lado: a aba ativa fica sempre à vista
  const menu = useRef<HTMLElement>(null);
  useEffect(() => {
    const n = menu.current, ativa = n?.querySelector<HTMLElement>(".ativa");
    if (n && ativa && n.scrollWidth > n.clientWidth) n.scrollTo({ left: ativa.offsetLeft - 20 });
  }, [tela]);
  return (
    <>
    <header className="lado">
      <div className="marca"><img src="/icone.svg" alt="" width={40} height={40} /><span>{tr("Upa")}<i>{tr("Build")}</i></span></div>
      <nav aria-label={tr("Telas")} ref={menu}>
        {TELAS.map((t) => (
          <button key={t.id} className={tela === t.id ? "ativa" : undefined} aria-current={tela === t.id ? "page" : undefined} onClick={() => irPara(t.id)}>
            <span>{t.nome}</span>
            {t.id === "arvore" && livres > 0 && <span className="conta" aria-label={tr("{0} para distribuir", pontosTexto(livres))}>{livres}</span>}
            {t.id === "atributos" && fracos > 0 && <span className="conta" aria-label={tr("{0} pontos fracos urgentes", fracos)}>{fracos}</span>}
            {t.id === "avaliar" && aVender > 0 && <span className="conta" aria-label={tr("{0} para vender", aVender)}>{aVender}</span>}
          </button>
        ))}
      </nav>
      <div className="pe-lado">
        <label className="campo">
          <span className="rotulo">{b ? tr("{0}, nível {1}", classe(b.ascensao ?? b.classe), b.nivel) : tr("Build do PoB2")}</span>
          <select value={escolha} onChange={(e) => abrirBuild(e.target.value)} aria-label={tr("Build do PoB2")}>
            <option value="">{tr("A do personagem do jogo")}</option>
            {builds.map((x) => <option key={x.arquivo} value={x.arquivo}>{x.arquivo.replace(/\.xml$/i, "")}, {classe(x.classe)} {x.nivel}</option>)}
          </select>
        </label>
        {irma && <button className="sobre-botao" onClick={() => abrirBuild(irma)}>{tr("Esta é a que você salvou. Abrir a que se atualiza sozinha")}</button>}
        {b && <span>{tr("Build salva em")} {dataHora(b.modificado)}</span>}
        <span>{painel?.liga ?? ""}</span>
        <BotaoDaVersao v={daVersao.v} abrir={abrirVersao} />
        <Ajustes escolha={escolha} abrirBuild={abrirBuild} />
        <Sobre />
        <span className={"estado" + (jogando ? " vivo" : "")}>
          {!log ? tr("Lendo o log…") : !log.encontrado ? tr("Client.txt não encontrado")
            : jogando ? tr("Jogo aberto, log ao vivo") : tr("Jogo fechado, último registro {0}", dataHora(log.sessao.ultima_linha))}
        </span>
      </div>
    </header>
    <CaixaDaVersao {...daVersao} aberta={versaoAberta} abrir={abrirVersao} />
    </>
  );
}
