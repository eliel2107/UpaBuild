import { useEffect, useRef, useState } from "react";
import { LinkTrade, buscar, enviar } from "./base";
import { dataHora, hora } from "./formato";
import { tr } from "./idioma";

type Fase = "nada" | "aviso" | "baixando" | "pronta" | "aofechar" | "feita" | "falhou";
type Acao = "baixar" | "cancelar" | "instalar" | "ao-fechar" | "entendi" | "avisar" | "nao-avisar" | "procurar";
interface Troca { quando: string; de: string | null; para: string; deu: boolean; pelo_app: boolean }
interface Versao {
  modo: "instalado" | "portatil" | "codigo"; ligado: boolean; atual: string; pagina: string; fase: Fase;
  registro: Troca[]; vista: string | null; sem_resposta: boolean; pausa_ate: string | null; em_dia: boolean;
  versao?: string; falha?: "download" | "instalacao" | null; tamanho?: number; baixados?: number; link?: string; novidades?: string[];
}

const mb = (bytes = 0) => Math.round(bytes / 1e6);

const NA_HORA: Partial<Record<Acao, Fase>> = { baixar: "baixando", cancelar: "aviso", "ao-fechar": "aofechar", entendi: "nada" };

/** A versão nova do programa. O servidor verifica e baixa; aqui só se acompanha. */
export function useVersao() {
  const [v, setV] = useState<Versao | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const baixando = v?.fase === "baixando";
  const pedidos = useRef(0);  // clique em andamento: a leitura pedida antes dele já não vale
  useEffect(() => {
    let lendo = false;  // uma leitura por vez: com o painel ocupado elas ficariam na fila
    const ler = () => {
      if (lendo) return;
      const antes = pedidos.current;
      lendo = true;
      buscar<Versao>("/api/versao").then((d) => { if (antes === pedidos.current) setV(d); }).catch(() => {}).finally(() => { lendo = false; });
    };
    ler();
    const t = setInterval(ler, baixando ? 700 : 15_000);
    return () => clearInterval(t);
  }, [baixando]);
  const fazer = async (acao: Acao) => {
    const antes = v, vez = ++pedidos.current;
    setErro(null);
    // Com o painel medindo a build, a resposta pode demorar: a tela já mostra o que foi pedido
    const logo = NA_HORA[acao];
    if (logo && v) setV({ ...v, baixados: 0, falha: null, fase: logo });
    try {
      const d = await enviar<Versao>("/api/versao", { acao });
      if (vez === pedidos.current) { pedidos.current++; setV(d); }
      return true;
    } catch (e) {
      if (vez === pedidos.current) { pedidos.current++; setV(antes); }
      setErro(e instanceof Error ? e.message : tr("Não deu certo."));
      return false;
    }
  };
  return { v, erro, fazer };
}
type Vez = ReturnType<typeof useVersao>;

function Trilho({ v }: { v: Versao }) {
  const total = v.tamanho || 1, feito = Math.min(v.baixados ?? 0, total);
  return (
    <span className="trilho" role="progressbar" aria-label={tr("Download")} aria-valuemin={0} aria-valuemax={mb(total)} aria-valuenow={mb(feito)}>
      <i style={{ width: `${(feito / total) * 100}%` }} />
    </span>
  );
}

/** As duas linhas do botão no menu. */
function resumo(v: Versao): [string, React.ReactNode] {
  switch (v.fase) {
    case "baixando": return [tr("Baixando {0}", v.versao), <Trilho v={v} />];
    case "pronta": return [tr("{0} pronta", v.versao), <small>{tr("falta instalar")}</small>];
    case "aofechar": return [tr("{0} pronta", v.versao), <small>{tr("instala ao fechar")}</small>];
    case "feita": return [tr("✓ Na {0}", v.versao), <small>{tr("ver o que mudou")}</small>];
    case "falhou": return [v.falha === "instalacao" ? tr("▲ Não instalou") : tr("▲ Download parou"), <small>{tr("tentar de novo")}</small>];
    default: return [tr("Versão {0}", v.versao), <small>{tr("ver o que mudou")}</small>];
  }
}

/** Se há atualização pendente, numa frase. */
function Situacao({ v }: { v: Versao }) {
  if (v.em_dia) return <p className="v-texto"><b className="sit-ok">{tr("✓ Você está na versão mais recente.")}</b> {tr("Conferido em {0}.", dataHora(v.vista!))}</p>;
  if (v.versao && v.fase !== "feita") return <p className="v-texto"><b className="sit-atencao">{tr("Saiu a versão {0}", v.versao)}.</b> {tr("Para atualizar, use o botão acima de Ajustes, no menu.")}</p>;
  if (v.pausa_ate) return <p className="v-texto"><b className="sit-atencao">{tr("▲ O GitHub pediu uma pausa nas consultas.")}</b> {tr("Ele limita quantas vezes cada computador pergunta por hora. O UpaBuild procura de novo sozinho às {0}.", hora(v.pausa_ate))}</p>;
  if (v.sem_resposta) return <p className="v-texto"><b className="sit-atencao">{tr("▲ Não deu para conferir se há versão nova.")}</b> {tr("O GitHub não respondeu. Veja a internet e procure de novo.")}</p>;
  if (v.ligado && !v.vista) return <p className="v-texto">{tr("Procurando versão nova…")}</p>;
  return <p className="v-texto">{tr("Procure para saber se há versão nova.")}</p>;
}

/** O registro das atualizações feitas neste computador, da mais nova para a mais antiga. */
function Registro({ v }: { v: Versao }) {
  return (
    <details className="v-registro">
      <summary>{tr("Registro de atualizações")} <span className="rotulo">{v.registro.length}</span></summary>
      {v.registro.length ? <ol>{v.registro.map((r) => (
        <li key={r.quando + r.para}>
          <b className={r.deu ? "sit-ok" : "sit-atencao"}>{r.deu ? "✓" : "▲"} {r.de ? `${r.de} → ${r.para}` : r.para}</b>
          <span>{!r.deu ? tr("não instalou") : r.pelo_app ? tr("pelo app") : r.de ? tr("instalada à mão") : tr("primeira no registro")}</span>
          <time dateTime={r.quando}>{dataHora(r.quando)}</time>
        </li>))}</ol> : <p className="regra">{tr("Nenhuma atualização registrada ainda.")}</p>}
    </details>
  );
}

/** Acima dos Ajustes: a versão em uso, numa linha, ou o botão da versão nova quando há uma. */
export function BotaoDaVersao({ v, abrir }: { v: Versao | null; abrir: (sim: boolean) => void }) {
  if (!v || v.modo === "codigo") return null;
  if (v.fase === "nada") return (
    <button id="botao-versao" className="sobre-botao" aria-haspopup="dialog" onClick={() => abrir(true)}>
      {v.em_dia ? tr("Versão {0} · em dia", v.atual) : tr("Versão {0}", v.atual)}
    </button>
  );
  const [titulo, linha] = resumo(v);
  return (
    <button id="botao-versao" className={"botao abre-ajustes nova-versao fase-" + v.fase} aria-haspopup="dialog" onClick={() => abrir(true)}>
      <i aria-hidden="true" /><span>{titulo}{linha}</span>
    </button>
  );
}

function Novidades({ v }: { v: Versao }) {
  return v.novidades?.length ? <ul className="v-novas">{v.novidades.map((n) => <li key={n}>{n}</li>)}</ul> : null;
}

/** A janela com o que mudou e o próximo passo. */
export function CaixaDaVersao({ v, erro, fazer, aberta, abrir }: Vez & { aberta: boolean; abrir: (sim: boolean) => void }) {
  const caixa = useRef<HTMLDialogElement>(null);
  const [saindo, setSaindo] = useState(false);
  const [procurando, setProcurando] = useState(false);
  const visivel = aberta && !!v;
  const fechar = () => { abrir(false); document.getElementById("botao-versao")?.focus(); };
  useEffect(() => { if (visivel) caixa.current?.showModal(); }, [visivel]);
  if (!visivel) return null;

  const instalar = async () => {
    setSaindo(true);
    if (await fazer("instalar")) window.close();  // a janela do programa pode se fechar; o instalador segue daí
    else setSaindo(false);
  };
  const procurar = async () => { setProcurando(true); await fazer("procurar"); setProcurando(false); };
  const [titulo, miolo, botoes] = ((): [string, React.ReactNode, React.ReactNode] => {
    switch (v.fase) {
      case "nada": return [tr("Versão {0}", v.atual), <><div role="status">{procurando ? <p className="v-texto">{tr("Procurando versão nova…")}</p> : <Situacao v={v} />}</div><Registro v={v} /></>, <>
        <button className="botao solido" disabled={procurando} onClick={procurar}>{tr("Procurar agora")}</button>
        <LinkTrade className="botao" href={v.pagina}>{tr("Ver no GitHub ↗")}</LinkTrade>
      </>];
      case "baixando": return [tr("Baixando a {0}", v.versao), <>
        <div className="v-anda"><Trilho v={v} /><span className="v-mb">{tr("{0} de {1} MB", mb(v.baixados), mb(v.tamanho))}</span></div>
        <p className="regra">{tr("Pode continuar usando. O UpaBuild não fecha sem você mandar.")}</p>
      </>, <button className="botao" onClick={() => fazer("cancelar")}>{tr("Cancelar")}</button>];
      case "pronta": return [tr("A {0} está pronta", v.versao),
        <p className="v-texto">{tr("O UpaBuild fecha, instala e abre de novo sozinho. Suas builds, marcações e ajustes continuam.")}</p>, <>
          <button className="botao solido" disabled={saindo} onClick={instalar}>{tr("Fechar e instalar")}</button>
          <button className="botao" disabled={saindo} onClick={async () => { if (await fazer("ao-fechar")) fechar(); }}>{tr("Instalar quando eu fechar")}</button>
        </>];
      case "aofechar": return [tr("A {0} entra quando você fechar", v.versao),
        <p className="v-texto">{tr("Na próxima vez que abrir, você já estará na versão nova.")}</p>,
        <button className="botao solido" disabled={saindo} onClick={instalar}>{tr("Instalar agora")}</button>];
      case "feita": return [tr("Agora você está na {0}", v.versao), <Novidades v={v} />,
        <button className="botao" onClick={() => { fechar(); fazer("entendi"); }}>{tr("Entendi")}</button>];
      case "falhou": return [v.falha === "instalacao" ? tr("A instalação não terminou") : tr("O download parou"),
        <p className="v-texto">{v.falha === "instalacao"
          ? tr("Você continua na {0}, que funciona normalmente.", v.atual)
          : tr("A internet caiu ou o arquivo chegou incompleto. Nada foi instalado e a {0} continua funcionando.", v.atual)}</p>, <>
          <button className="botao solido" onClick={() => fazer("baixar")}>{tr("Tentar de novo")}</button>
          <LinkTrade className="botao" href={v.pagina}>{tr("Baixar pelo site ↗")}</LinkTrade>
        </>];
      default: return [tr("Saiu a versão {0}", v.versao), <>
        <p className="rotulo">{v.modo === "portatil" ? tr("Você usa a {0} portátil. São {1} MB.", v.atual, mb(v.tamanho)) : tr("Você usa a {0}. São {1} MB.", v.atual, mb(v.tamanho))}</p>
        <Novidades v={v} />
        {v.modo === "portatil" && <p className="regra">{tr("Descompacte a nova e copie a pasta meus-dados da antiga para dentro dela.")}</p>}
      </>, v.modo === "portatil"
        ? <LinkTrade className="botao solido" href={v.link ?? v.pagina}>{tr("Baixar o zip ↗")}</LinkTrade>
        : <button className="botao solido" onClick={() => fazer("baixar")}>{tr("Atualizar")}</button>];
    }
  })();
  return (
    <dialog ref={caixa} className="dialogo versao" id="versao" aria-labelledby="v-titulo" onClose={fechar}>
      <header><h2 id="v-titulo">{titulo}</h2><button className="fechar" aria-label={tr("Fechar")} onClick={fechar}>✕</button></header>
      {miolo}
      {erro && <p className="ultima-vez sit-erro" role="alert">{erro}</p>}
      <div className="v-acoes">{botoes}</div>
    </dialog>
  );
}

/** Nos Ajustes: parar de verificar se saiu versão nova. */
export function AvisoDeVersao({ aberta }: { aberta: boolean }) {
  const [v, setV] = useState<Versao | null>(null);
  const [erro, setErro] = useState(false);
  const [procurando, setProcurando] = useState(false);
  useEffect(() => { if (aberta) buscar<Versao>("/api/versao").then(setV).catch(() => {}); }, [aberta]);
  if (!v || v.modo === "codigo") return null;
  const procurar = async () => {
    setProcurando(true); setErro(false);
    try { setV(await enviar<Versao>("/api/versao", { acao: "procurar" })); } catch { setErro(true); } finally { setProcurando(false); }
  };
  const mudar = (sim: boolean) => {
    setErro(false);
    enviar<Versao>("/api/versao", { acao: sim ? "avisar" : "nao-avisar" }).then(setV).catch(() => setErro(true));
  };
  return (
    <>
      <h3>{tr("Versões do UpaBuild")}</h3>
      <div className="ajuste-linha" role="status" style={{ marginBottom: 12 }}>
        <Situacao v={v} /><button className="botao" disabled={procurando} onClick={procurar}>{procurando ? tr("Procurando versão nova…") : tr("Procurar agora")}</button>
      </div>
      <label className="aceite" style={{ margin: 0 }}>
        <input type="checkbox" checked={v.ligado} onChange={(e) => mudar(e.target.checked)} />
        <span>{tr("Avisar quando sair versão nova")}</span>
      </label>
      <p className="regra" style={{ marginTop: 8 }}>{tr("Ao abrir, o UpaBuild pergunta ao GitHub qual é a última versão; nada sobre você ou o seu personagem é enviado. Só baixa e instala quando você clicar. Você está na {0}.", v.atual)}</p>
      <Registro v={v} />
      {erro && <p className="ultima-vez sit-erro" role="alert">{tr("Não deu certo.")}</p>}
    </>
  );
}
