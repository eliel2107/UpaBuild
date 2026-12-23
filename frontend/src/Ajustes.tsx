import { useEffect, useRef, useState } from "react";
import { buscar, enviar } from "./base";
import { AtualizacaoAutomatica, useConta } from "./Conta";
import type { ConfigDaJanelinha } from "./Janelinha";
import type { AbrirBuild } from "./Menu";
import { AvisoDeVersao } from "./Versao";
import { IDIOMAS, idioma, mudarIdioma, tr } from "./idioma";

const TEMAS = [
  { id: "brasa", nome: "Brasa" },
  { id: "divino", nome: "Divino" },
  { id: "vaal", nome: "Vaal" },
  { id: "gelo", nome: "Gelo" },
];
const temaGuardado = () => TEMAS.find((t) => t.id === localStorage.getItem("tema"))?.id ?? "brasa";
export const aplicarTema = (id = temaGuardado()) => { document.documentElement.dataset.tema = id; };

export interface ConfigDoAtalho { ligado: boolean; tecla: string; direto: boolean; teclas: string[]; ocupada: boolean; disponivel: boolean }

/** A tecla que avalia o item copiado no jogo. Quem usa em mais de um lugar vê a mesma escolha. */
export function useAtalho(): [ConfigDoAtalho | null, (c: ConfigDoAtalho) => void] {
  const [atalho, setAtalho] = useState<ConfigDoAtalho | null>(null);
  useEffect(() => {
    const ouvir = (e: Event) => setAtalho((e as CustomEvent<ConfigDoAtalho>).detail);
    window.addEventListener("atalho", ouvir);
    buscar<ConfigDoAtalho>("/api/atalho").then(setAtalho).catch(() => {});
    return () => window.removeEventListener("atalho", ouvir);
  }, []);
  return [atalho, (c) => window.dispatchEvent(new CustomEvent("atalho", { detail: c }))];
}

/** Amostra do perfil: o próprio atributo do tema pinta a miniatura com as cores dele. */
const Amostra = ({ id }: { id: string }) => <span className="amostra" data-tema={id} aria-hidden="true"><i /><i /><b /><em /></span>;

/** Cores do painel, atualização automática e tecla do atalho. */
export function Ajustes({ escolha, abrirBuild }: { escolha: string; abrirBuild: AbrirBuild }) {
  const [aberta, setAberta] = useState(false);
  const daConta = useConta(aberta);
  const { ligada, ultimo } = daConta.conta ?? { ligada: false, ultimo: null };
  const caixa = useRef<HTMLDialogElement>(null);
  const [tema, setTema] = useState(temaGuardado);
  const [atalho, avisar] = useAtalho();
  const [janelinha, setJanelinha] = useState<ConfigDaJanelinha | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const trocarTema = (id: string) => { localStorage.setItem("tema", id); aplicarTema(id); setTema(id); };
  const abrir = () => {
    setAberta(true);
    caixa.current?.showModal();
    buscar<ConfigDoAtalho>("/api/atalho").then(avisar).catch(() => {});  // "ocupada" só se sabe depois de abrir o jogo
    buscar<ConfigDaJanelinha>("/api/janelinha").then(setJanelinha).catch(() => {});
  };
  const porJanelinha = async (muda: Partial<ConfigDaJanelinha>) => {
    setErro(null);
    try { setJanelinha(await enviar<ConfigDaJanelinha>("/api/janelinha", muda)); }
    catch (e) { setErro(e instanceof Error ? e.message : tr("Não deu para salvar.")); }
  };
  const configurar = async (ligado: boolean, tecla: string, direto: boolean) => {
    setErro(null);
    try { avisar(await enviar<ConfigDoAtalho>("/api/atalho", { ligado, tecla, direto })); }
    catch (e) { setErro(e instanceof Error ? e.message : tr("Não deu para salvar.")); }
  };
  return (
    <>
      <button className="botao abre-ajustes" onClick={abrir}>
        <i aria-hidden="true" />
        <span>{tr("Ajustes")}<small className={!ligada ? undefined : ultimo && !ultimo.ok ? "sit-atencao" : "sit-ok"}>{!ligada ? tr("idioma, cores e atualização") : ultimo && !ultimo.ok ? tr("▲ atualização com problema") : tr("✓ atualização ligada")}</small></span>
      </button>
      <dialog ref={caixa} className="dialogo" aria-labelledby="titulo-ajustes" onClose={() => setAberta(false)}>
        <header>
          <h2 id="titulo-ajustes">{tr("Ajustes")}</h2>
          <button className="fechar" aria-label={tr("Fechar")} onClick={() => { setAberta(false); caixa.current?.close(); }}>✕</button>
        </header>
        <h3>{tr("Idioma")}</h3>
        <div className="temas" role="group" aria-label={tr("Idioma do painel")}>
          {IDIOMAS.map((i) => (
            <button key={i.id} lang={i.id} aria-pressed={idioma() === i.id} onClick={() => idioma() !== i.id && mudarIdioma(i.id)}>{i.nome}</button>
          ))}
        </div>
        <p className="regra" style={{ marginTop: 8 }}>{tr("Os nomes de itens, mods e gemas seguem o idioma do jogo quando há tradução.")}</p>
        <h3>{tr("Perfil de cores")}</h3>
        <div className="temas" role="group" aria-label={tr("Cores do painel")}>
          {TEMAS.map((t) => (
            <button key={t.id} aria-pressed={tema === t.id} onClick={() => trocarTema(t.id)}><Amostra id={t.id} />{t.nome}</button>
          ))}
        </div>
        <AtualizacaoAutomatica {...daConta} aberta={aberta} escolha={escolha} abrirBuild={abrirBuild} />
        {atalho?.disponivel && (
          <>
            <h3>{tr("Avaliar sem sair do jogo")}</h3>
            <div className="ajuste-linha">
              <label className="aceite" style={{ margin: 0 }}>
                <input type="checkbox" checked={atalho.ligado} onChange={(e) => configurar(e.target.checked, atalho.tecla, atalho.direto)} />
                <span>{tr("Usar o atalho")}</span>
              </label>
              <select className="entrada" value={atalho.tecla} disabled={!atalho.ligado} aria-label={tr("Tecla do atalho")} onChange={(e) => configurar(atalho.ligado, e.target.value, atalho.direto)}>
                {atalho.teclas.map((t) => <option key={t}>{t}</option>)}
              </select>
            </div>
            <label className="aceite" style={{ margin: "12px 0 0" }}>
              <input type="checkbox" checked={atalho.ligado && atalho.direto} disabled={!atalho.ligado} onChange={(e) => configurar(atalho.ligado, atalho.tecla, e.target.checked)} />
              <span>{tr("Com a tela Avaliar aberta, só o Ctrl+C basta")}</span>
            </label>
            <p className="regra" style={{ marginTop: 8 }}>
              {tr("No jogo, passe o mouse na peça e aperte Ctrl+C. De outra tela do painel, aperte")} {atalho.tecla} {tr("em seguida. Só funciona com o jogo na frente. O UpaBuild lê uma vez o que você copiou e descarta o que não for item.")}
            </p>
            {atalho.ligado && atalho.ocupada && <p className="ultima-vez sit-atencao" role="status">{tr("Outro programa já usa")} {atalho.tecla}{tr(". Escolha outra tecla.")}</p>}
          </>
        )}
        {janelinha?.disponivel && (
          <>
            <h3>{tr("Modo campanha")}<small className="rotulo">{tr("Atos 1 a 6")}</small></h3>
            <div className="ajuste-linha">
              <label className="aceite" style={{ margin: 0 }}>
                <input type="checkbox" checked={janelinha.ligada} onChange={(e) => porJanelinha({ ligada: e.target.checked })} />
                <span>{tr("Mostrar a janelinha por cima do jogo")}</span>
              </label>
              <select className="entrada" value={janelinha.posicao ? "" : janelinha.lado} disabled={!janelinha.ligada} aria-label={tr("Lugar da janelinha")} onChange={(e) => porJanelinha({ lado: e.target.value as ConfigDaJanelinha["lado"] })}>
                {janelinha.posicao && <option value="" disabled>{tr("Onde você soltou")}</option>}
                <option value="esquerda">{tr("À esquerda")}</option>
                <option value="direita">{tr("À direita")}</option>
              </select>
              <select className="entrada" value={janelinha.transparencia} disabled={!janelinha.ligada} aria-label={tr("Transparência da janelinha")} onChange={(e) => porJanelinha({ transparencia: Number(e.target.value) })}>
                {[0, 15, 30, 45, 60].map((v) => <option key={v} value={v}>{v ? tr("{0}% transparente", v) : tr("Sem transparência")}</option>)}
              </select>
            </div>
            <p className="regra" style={{ marginTop: 8 }}>
              {tr("Arraste a janelinha para onde quiser na tela: ela lembra o lugar. Ao trocar a transparência, ela aparece por uns segundos para você ver como fica.")}
            </p>
            <p className="regra" style={{ marginTop: 8 }}>
              {tr("Uma linha com o próximo passo da campanha. Só aparece com o jogo na frente e você na campanha. O UpaBuild lê no log do jogo a área, o nível e as mortes; os passos é você que marca. Ele não aperta nada por você. O jogo precisa estar em janela, com ou sem borda.")}
            </p>
          </>
        )}
        <AvisoDeVersao aberta={aberta} />
        {erro && <p className="ultima-vez sit-erro" role="alert">{erro}</p>}
      </dialog>
    </>
  );
}
