import { useEffect, useRef, useState } from "react";
import { Arte, Encaixe, buscar, enviar } from "./base";
import { num } from "./formato";
import { LOCAL, tr } from "./idioma";

interface Passo { texto: string; tipo: "obrigatorio" | "vale" | "pula"; ganho: string; dica: string; icone: string; feito: boolean }
interface Gema { nome: string; icone: string | null; nivel: number; alvo: boolean }
type Rota = { passagem: false } | {
  passagem: true; personagem: string | null; nivel: number; parte: number; ato: number; trilha: ("foi" | "aqui" | "")[]; nome: string; nivel_area: number;
  na_cidade: boolean; sai: string; como: string; passos: Passo[]; abaixo: number; nivel_baixo: boolean; volta: boolean;
  minutos: number | null; mortes: number; outro: { nome: string; minutos: number | null } | null;
  build: { gemas: Gema[]; dica: { icone: string | null; texto: string } | null; ponto: { nome: string; rumo: string | null } | null } | null;
};
export interface ConfigDaJanelinha { ligada: boolean; lado: "esquerda" | "direita"; completa: boolean; posicao: object | null; transparencia: number; disponivel: boolean }
type Programa = { pywebview?: { api?: { altura?: (v: number) => void; pegar?: () => void; soltar?: () => void } } };

const TIPO: Record<Passo["tipo"], string> = { obrigatorio: tr("obrigatório"), vale: tr("vale a pena"), pula: tr("pode pular") };
const minutos = (v: number) => tr("{0} min", v.toLocaleString(LOCAL, { maximumFractionDigits: 1 }));

const Seta = ({ abre }: { abre: boolean }) => (
  <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={abre ? "M4 7l5 5 5-5" : "M4 11l5-5 5 5"} />
  </svg>
);

/** A janelinha por cima do jogo (`sobreposta.py`): a parte da campanha em que o jogador está. Troca sozinha com o log. */
export function Janelinha() {
  const [rota, setRota] = useState<Rota | null>(null);
  const [config, setConfig] = useState<ConfigDaJanelinha | null>(null);
  const caixa = useRef<HTMLElement>(null);

  useEffect(() => {
    document.documentElement.classList.add("so-janelinha");
    const ler = () => {
      buscar<Rota>("/api/rota").then(setRota).catch(() => {});
      buscar<ConfigDaJanelinha>("/api/janelinha").then(setConfig).catch(() => {});
    };
    ler();
    const fluxo = new EventSource("/api/log/fluxo");
    fluxo.onmessage = ler;
    return () => fluxo.close();
  }, []);

  useEffect(() => {  // a janela do Windows acompanha a altura do que está escrito
    if (!caixa.current) return;
    const dizer = () => (window as Programa).pywebview?.api?.altura?.(Math.ceil(caixa.current?.getBoundingClientRect().height ?? 0));
    const olho = new ResizeObserver(dizer);
    olho.observe(caixa.current);
    window.addEventListener("pywebviewready", dizer);
    return () => { olho.disconnect(); window.removeEventListener("pywebviewready", dizer); };
  }, [rota === null || config === null]);

  useEffect(() => {  // arrastar por qualquer parte que não seja botão; quem move a janela é o programa
    const raiz = document.documentElement;
    let inicio: PointerEvent | null = null, pega = false;
    const api = () => (window as Programa).pywebview?.api;
    const soltar = () => { if (pega) api()?.soltar?.(); inicio = null; pega = false; };
    const apertar = (e: PointerEvent) => {
      if (e.button !== 0 || (e.target as Element).closest("button")) return;
      inicio = e;
      raiz.setPointerCapture(e.pointerId);  // o mouse pode sair da janela no caminho
    };
    const mover = (e: PointerEvent) => {
      if (!inicio) return;
      if (!(e.buttons & 1)) return soltar();
      if (!pega && Math.hypot(e.screenX - inicio.screenX, e.screenY - inicio.screenY) > 4) { pega = true; api()?.pegar?.(); }
    };
    const naoLevar = (e: Event) => e.preventDefault();  // a figura do passo não se arrasta sozinha
    raiz.addEventListener("pointerdown", apertar);
    raiz.addEventListener("pointermove", mover);
    raiz.addEventListener("lostpointercapture", soltar);
    raiz.addEventListener("dragstart", naoLevar);
    return () => {
      raiz.removeEventListener("pointerdown", apertar);
      raiz.removeEventListener("pointermove", mover);
      raiz.removeEventListener("lostpointercapture", soltar);
      raiz.removeEventListener("dragstart", naoLevar);
    };
  }, []);

  if (!rota || !config) return null;
  if (!rota.passagem) return <section ref={caixa} className="janelinha curta"><div><small>{tr("Esperando você entrar na campanha")}</small></div></section>;

  const marcar = (passo: number, feito: boolean) => enviar<Rota>("/api/rota", { parte: rota.parte, passo, feito }).then(setRota).catch(() => {});
  const ver = (completa: boolean) => enviar<ConfigDaJanelinha>("/api/janelinha", { completa }).then(setConfig).catch(() => {});
  const n = rota.passos.findIndex((p) => !p.feito && p.tipo !== "pula");
  const agora = n < 0 ? null : rota.passos[n];
  const titulo = agora?.texto ?? tr("Siga para {0}", rota.sai);
  const nivelBaixo = tr("Nível {0}, área {1}", rota.nivel, rota.nivel_area);

  if (!config.completa) {
    return (
      <section ref={caixa} className="janelinha curta">
        <Arte src={agora?.icone ?? rota.passos[0].icone} />
        <div>
          <strong>{titulo}</strong>
          <small>{rota.nivel_baixo ? <span className="sit-atencao">▲ {nivelBaixo}</span> : agora ? agora.ganho || agora.dica : rota.como}</small>
        </div>
        {agora && <button aria-label={tr("Marcar como feito: {0}", titulo)} onClick={() => marcar(n, true)}>✓</button>}
        <button aria-label={tr("Mostrar a janela completa")} onClick={() => ver(true)}><Seta abre /></button>
      </section>
    );
  }
  const { build } = rota;
  return (
    <section ref={caixa} className="janelinha">
      <header>
        <h1>{rota.nome}</h1>
        <p>{tr("Ato {0}, parte {1} de {2} · você {3} · área {4}", rota.ato, rota.trilha.indexOf("aqui") + 1, rota.trilha.length, rota.nivel, rota.nivel_area)}</p>
        <button aria-label={tr("Reduzir para uma linha")} onClick={() => ver(false)}><Seta abre={false} /></button>
      </header>
      <div className="jl-trilha" aria-hidden="true">
        {rota.trilha.map((x, i) => <i key={i} className={x || undefined} />)}
      </div>
      {rota.nivel_baixo && <p className="jl-alerta"><b>▲ {tr("Nível baixo.")}</b> {tr("Você está {0} abaixo da área. Suba um pouco antes do chefe.", rota.abaixo)}</p>}
      <div className="jl-agora">
        <Arte src={agora?.icone ?? rota.passos[0].icone} alternativa={<i />} />
        <span className="jl-placa">{agora ? tr("Agora") : tr("Tudo feito")}</span>
        {agora && <button aria-label={tr("Marcar como feito: {0}", titulo)} onClick={() => marcar(n, true)}>✓ {tr("Feito")}</button>}
        <div>
          <strong>{titulo}</strong>
          <small>{agora ? <>{agora.ganho && <span className={agora.tipo === "vale" ? "sit-ok" : undefined}>{agora.ganho}{agora.dica && "."}</span>} {agora.dica}</> : rota.como}</small>
        </div>
      </div>
      <ul className="jl-passos">
        {rota.passos.map((p, i) => i !== n && (
          <li key={i}>
            <button aria-pressed={p.feito} onClick={() => marcar(i, !p.feito)}>
              <i aria-hidden="true">{p.feito && "✓"}</i><span>{p.texto}</span><em className={p.tipo === "vale" ? "sit-ok" : undefined}>{TIPO[p.tipo]}</em>
            </button>
          </li>
        ))}
      </ul>
      {agora && <p className="jl-saida">{tr("Depois:")} <b>{rota.sai}</b>. {rota.como}</p>}
      {build && (
        <div className="jl-build">
          {!rota.nivel_baixo && (
            <div className="jl-gemas">
              {build.gemas.map((g) => (
                <span key={g.nome} className={(g.nivel > rota.nivel ? "fechada" : "") + (g.alvo ? " alvo" : "")} data-nivel={tr("nv {0}", g.nivel)}><Encaixe nome={g.nome} icone={g.icone} /></span>
              ))}
            </div>
          )}
          {build.dica && <p><Encaixe nome={build.dica.texto} icone={build.dica.icone} /><span>{build.dica.texto}</span></p>}
          {build.ponto && <p><i /><span>{tr("Próximo ponto:")} <b>{build.ponto.nome}</b>{build.ponto.rumo && tr(", a caminho de {0}", build.ponto.rumo)}</span></p>}
        </div>
      )}
      {(rota.mortes > 0 || rota.outro?.minutos != null || (!rota.volta && rota.minutos !== null)) && <footer>
        <span>{!rota.volta && rota.minutos !== null && <>{tr("Você:")} <b>{minutos(rota.minutos)}</b></>}{rota.outro?.minutos != null && <> · {rota.outro.nome}: {minutos(rota.outro.minutos)}</>}</span>
        <span>{rota.mortes > 0 && (rota.mortes === 1 ? tr("1 morte") : tr("{0} mortes", num(rota.mortes)))}</span>
      </footer>}
    </section>
  );
}
