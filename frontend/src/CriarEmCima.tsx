import { useEffect, useState } from "react";
import { dataHora, num, preco as numeroDoPreco } from "./formato";
import { Arte, LinkTrade, enviar } from "./base";
import { LOCAL, tr } from "./idioma";

interface MoedaDoCraft { id: string; nome: string; cada: number | null; fraco: boolean }
interface Presagio extends MoedaDoCraft { codigo: number; rotulo: string; contra: string | null }
interface Craft {
  id: string; nome: string; moeda: MoedaDoCraft; metodo: string; risco: "ok" | "atencao" | "erro"; resumo: string; texto: string; garante: string | null; presagios: Presagio[];
}
interface Passo extends MoedaDoCraft { vezes: number; etapa: "azul" | "raro"; texto: string; pare: string | null }
interface Garantia extends MoedaDoCraft { garante: string; trade: string }
interface AnaliseDoCraft {
  base: string; base_pt: string; raridade: string; nivel: number | null; precos_de: string | null;
  placa: "boa" | "limite" | "nao" | "terminar" | "trocar" | "pronto" | "fraco" | "travado"; porque: string;
  simulador: string | null; fora?: number;
  // base branca ou azul
  alcance?: { id: string; mod: string; cheio: boolean; topo: string; nivel_do_topo: number; tambem: string | null }[];
  passos?: Passo[]; garantias?: Garantia[]; exaltados?: MoedaDoCraft[]; faltam?: number; trade_base?: string; trade_prontas?: string;
  // rara
  certo?: boolean; crafts?: Craft[]; mods?: { mod: string; lado: string | null; tier: number | null; forte: boolean }[];
}
export interface EstadoDoCraft { r: AnaliseDoCraft | null; erro: string | null }

const PLACA: Record<AnaliseDoCraft["placa"], string> = {
  boa: tr("Boa para criar"), limite: tr("Dá, com limite"), nao: tr("Não crie nesta"), terminar: tr("Dá para terminar"),
  trocar: tr("Dá para trocar um mod"), pronto: tr("Já está pronta"), fraco: tr("Não compensa mexer"), travado: tr("Não dá mais para mexer"),
};
const APAGADAS = ["nao", "fraco", "travado"];
const SINAL = { ok: "✓", atencao: "▾", erro: "✕" };

/** A análise do item para craft; só é pedida com a aba aberta. */
export function useCriar(texto: string | null): EstadoDoCraft {
  const [estado, setEstado] = useState<EstadoDoCraft & { de: string | null }>({ r: null, erro: null, de: null });
  useEffect(() => {
    if (!texto) return;
    let vale = true;
    enviar<AnaliseDoCraft>("/api/avaliar/criar", { texto }).then(
      (r) => { if (vale) setEstado({ r, erro: null, de: texto }); },
      (e) => { if (vale) setEstado({ r: null, erro: e instanceof Error ? e.message : tr("O servidor do painel não respondeu."), de: texto }); });
    return () => { vale = false; };
  }, [texto]);
  return estado.de === texto ? estado : { r: null, erro: null };
}

const curto = (v: number) => (v >= 1 && v < 100 ? v.toLocaleString(LOCAL, { maximumFractionDigits: 1 }) : numeroDoPreco(v));
const emExalted = (v: number | null) => (v === null ? tr("sem preço") : `${curto(v)} Exalted`);
const soma = (partes: (number | null)[]) => (partes.some((p) => p === null) ? null : partes.reduce<number>((s, p) => s + p!, 0));
const lerNumero = (t: string) => {
  const v = Number(t.trim().replace(/\./g, t.includes(",") ? "" : ".").replace(",", "."));
  return t.trim() && v >= 0 ? v : null;
};
const figura = (id: string) => `/api/icone/item?${new URLSearchParams({ base: id, raridade: "NORMAL" })}`;

/** O veredito e até onde os mods chegam: fica ao lado da peça. */
export function NotaDaBase({ estado: { r, erro } }: { estado: EstadoDoCraft }) {
  if (erro) return <p className="sit-erro" role="alert">{erro}</p>;
  if (!r) return <div className="esqueleto" style={{ height: 220 }} aria-busy="true" />;
  return <>
    <h1 className={"placa entra media" + (APAGADAS.includes(r.placa) ? " neutra" : "")}>{PLACA[r.placa]}</h1>
    <p className="porque">{r.porque}</p>
    {r.certo === false && <p className="cuidado">{tr("Pelo Ctrl+C não dá para saber o lado de todos os mods. Com Ctrl+Alt+C o jogo diz o que é prefixo e o que é sufixo, e a conta fica exata.")}</p>}
    {r.alcance && r.alcance.length > 0 && <>
      <h2 className="ce-titulo">{tr("Até onde os mods chegam nesta base")}</h2>
      <ul className="ce-alcance">
        {r.alcance.map((a) => (
          <li key={a.id}>
            <span className={a.cheio ? "sit-ok" : "sit-atencao"} aria-hidden="true">{a.cheio ? "✓" : "▾"}</span>
            <span>{a.mod}</span>
            <small>{a.cheio ? tr("o máximo") : tr("o máximo é {0}, no nível {1}", a.topo, a.nivel_do_topo)}{a.tambem && ` (${a.tambem})`}</small>
          </li>
        ))}
      </ul>
    </>}
  </>;
}

export function Criar({ r }: { r: AnaliseDoCraft }) {
  if (r.placa === "travado") return null;
  const veioDe = r.precos_de ? tr("Preços das moedas de {0}, do poe.ninja.", dataHora(r.precos_de)) : tr("Sem os preços do poe.ninja agora.");
  return <>
    {r.passos ? (r.placa === "nao" ? null : <Caminho r={r} />) : <Avancados r={r} />}
    <p className="regra ce-fonte">{veioDe} {tr("Mods e níveis dos dados do PoB2. As chances do Craft of Exile são estimativas da comunidade.")}</p>
  </>;
}

/** Peça rara: um craft por vez, com o custo, e o link do simulador já montado. */
function Avancados({ r }: { r: AnaliseDoCraft }) {
  const crafts = r.crafts ?? [];
  const essencias = crafts.filter((c) => c.id.startsWith("essencia:"));
  const [qual, setQual] = useState(crafts[0]?.id);
  const [essencia, setEssencia] = useState(essencias[0]?.id);
  const [marcados, setMarcados] = useState<string[]>([]);
  const cartoes = crafts.filter((c) => !c.id.startsWith("essencia:") || c.id === essencia);
  const atual = cartoes.find((c) => c.id === qual) ?? cartoes[0];
  if (!atual) return null;
  const naEssencia = atual.id.startsWith("essencia:");
  const postos = atual.presagios.filter((p) => marcados.includes(p.id));
  const total = soma([atual.moeda.cada, ...postos.map((p) => p.cada)]);
  const url = r.simulador + "&method=" + encodeURIComponent(atual.metodo) + (postos.length ? "&omens=" + encodeURIComponent(postos.map((p) => p.codigo).join(",")) : "");
  const marcar = (p: Presagio) => setMarcados(marcados.includes(p.id) ? marcados.filter((m) => m !== p.id) : [...marcados.filter((m) => m !== p.contra), p.id]);
  return (
    <section className="bloco">
      <h2>{tr("O que dá para fazer nela")}</h2>
      <p className="regra">{tr("Escolha um craft e veja o custo. O botão abre o Craft of Exile com o item e a sua escolha já marcados.")}</p>
      <div className="ce-crafts" role="group" aria-label={tr("Craft")}>
        {cartoes.map((c) => (
          <button key={c.id} aria-pressed={c === atual} onClick={() => { setQual(c.id); setMarcados([]); }}>
            <span className="ce-figura"><Arte src={figura(c.moeda.id)} /></span>
            <b>{c.id.startsWith("essencia:") && essencias.length > 1 ? tr("Essência") : c.nome}</b>
            <span className="ce-custo">{emExalted(c.moeda.cada)}</span>
            <small className={"sit-" + c.risco}><span aria-hidden="true">{SINAL[c.risco]}</span> {c.resumo}</small>
          </button>
        ))}
      </div>
      <div className="ce-detalhe" aria-live="polite">
        <div>
          <h3>{atual.nome}</h3>
          <p>{atual.texto}{atual.garante && <> <b>{atual.garante}</b></>}</p>
          {naEssencia && essencias.length > 1 && <fieldset className="ce-opcoes">
            <legend>{tr("Qual essência")}</legend>
            {essencias.map((e) => (
              <label key={e.id}>
                <input type="radio" name="essencia" checked={e.id === essencia} onChange={() => { setEssencia(e.id); setQual(e.id); }} />
                <Arte src={figura(e.moeda.id)} alternativa={<span />} />
                <span><b>{e.garante}</b><small>{e.nome}, {emExalted(e.moeda.cada)}</small></span>
              </label>
            ))}
          </fieldset>}
          {atual.presagios.length > 0 && <fieldset className="ce-opcoes">
            <legend>{tr("Presságio, se quiser controlar mais")}</legend>
            {atual.presagios.map((p) => (
              <label key={p.id}>
                <input type="checkbox" checked={marcados.includes(p.id)} onChange={() => marcar(p)} />
                <Arte src={figura(p.id)} alternativa={<span />} />
                <span><b>{p.rotulo}</b><small>{p.nome}, {emExalted(p.cada)}</small></span>
              </label>
            ))}
          </fieldset>}
        </div>
        <aside>
          <span className="rotulo">{tr("Vai para o simulador")}</span>
          <div className="ce-leva">
            <Arte src={`/api/icone/item?${new URLSearchParams({ base: r.base })}`} />
            {[atual.moeda, ...postos].map((m) => <span key={m.id}><i aria-hidden="true">+</i><Arte src={figura(m.id)} /></span>)}
          </div>
          <p className="ce-total">{emExalted(total)}{total !== null && <small> {tr("por tentativa")}</small>}</p>
          <LinkTrade className="botao solido" href={url}>{tr("Simular no Craft of Exile ↗")}</LinkTrade>
          {!!r.fora && <p className="regra">{r.fora === 1 ? tr("1 mod não foi reconhecido e não vai junto.") : tr("{0} mods não foram reconhecidos e não vão juntos.", r.fora)}</p>}
        </aside>
      </div>
    </section>
  );
}

/** Base branca ou azul: os passos até o raro, a conta e as tentativas anotadas. */
function Caminho({ r }: { r: AnaliseDoCraft }) {
  const garantias = r.garantias ?? [], exaltados = r.exaltados ?? [], faltam = r.faltam ?? 3;
  const [qual, setQual] = useState(garantias[0]?.id);
  const [maior, setMaior] = useState(false);
  const garantia = garantias.find((g) => g.id === qual);
  const fim = exaltados[maior ? 1 : 0];
  const passos: Passo[] = [...(r.passos ?? []),
    ...(garantia ? [{ ...garantia, vezes: 1, etapa: "raro" as const, texto: tr("Vira raro e garante pelo menos {0}.", garantia.garante), pare: tr("Este é o único mod garantido do caminho.") }] : []),
    { ...fim, vezes: faltam, etapa: "raro", texto: maior ? tr("Completa os 6 mods, sem os mais fracos.") : tr("Completa os 6 mods. Pode sair mod fraco."), pare: tr("Pare antes se o item já vende bem, ou se os dois primeiros saíram ruins.") }];
  const custo = (quais: Passo[]) => soma(quais.map((p) => (p.cada === null ? null : p.cada * p.vezes)));
  const azuis = passos.filter((p) => p.etapa === "azul");
  return <>
    <section className="bloco">
      <div className="ce-cabeca">
        <div><h2>{tr("Caminho até o raro")}</h2><p className="regra">{tr("Começa barato e só gasta mais se sair coisa boa. Os mods aleatórios são sorte: o jogo não publica as chances.")}</p></div>
        <div className="ce-escolhas">
          {garantias.length > 1 && <label className="campo"><span className="rotulo">{tr("O que garantir")}</span>
            <select value={qual} onChange={(e) => setQual(e.target.value)}>{garantias.map((g) => <option key={g.id} value={g.id}>{g.garante}</option>)}</select></label>}
          <div className="segmentos" role="group" aria-label={tr("Moeda do último passo")}>
            {exaltados.map((e, i) => <button key={e.id} aria-pressed={maior === (i === 1)} onClick={() => setMaior(i === 1)}>{e.nome}</button>)}
          </div>
        </div>
      </div>
      <ol className="ce-caminho">
        {passos.map((p) => (
          <li key={p.id}>
            <span className="ce-figura"><Arte src={figura(p.id)} />{p.vezes > 1 && <b>{p.vezes}x</b>}</span>
            <h3>{p.nome}</h3>
            <p>{p.texto}</p>
            <span className="ce-custo">{emExalted(p.cada === null ? null : p.cada * p.vezes)}</span>
            {p.pare && <span className="ce-pare">{p.pare}</span>}
          </li>
        ))}
      </ol>
      {r.simulador && <div className="acoes"><LinkTrade className="botao" href={r.simulador}>{tr("Simular esta base no Craft of Exile ↗")}</LinkTrade></div>}
    </section>
    <Conta r={r} azul={azuis.length ? custo(azuis) : null} tudo={custo(passos)} prontas={garantia?.trade ?? r.trade_prontas} />
  </>;
}

interface Tentativa { r: "azul" | "ruim" | "boa"; c: number; v: number }
const GUARDADO = "tentativas-de-craft";
const lerTentativas = (): Record<string, Tentativa[]> => {
  try { const d = JSON.parse(localStorage.getItem(GUARDADO) ?? "{}"); return d && typeof d === "object" ? d : {}; } catch { return {}; }
};

function Conta({ r, azul, tudo, prontas }: { r: AnaliseDoCraft; azul: number | null; tudo: number | null; prontas?: string }) {
  const [base, setBase] = useState("");
  const [venda, setVenda] = useState("");
  const [feitas, setFeitas] = useState<Tentativa[]>(() => lerTentativas()[r.base] ?? []);
  const pb = lerNumero(base), pv = lerNumero(venda);
  const ateOAzul = pb === null || azul === null ? null : pb + azul, completo = pb === null || tudo === null ? null : pb + tudo;
  const pronta = completo !== null && pv !== null;
  const cabem = pronta && completo > 0 ? Math.floor(pv / completo + 1e-9) : 0;
  const guardar = (lista: Tentativa[]) => {
    const todas = { ...lerTentativas(), [r.base]: lista };
    if (!lista.length) delete todas[r.base];
    localStorage.setItem(GUARDADO, JSON.stringify(todas)); setFeitas(lista);
  };
  const anotar = (como: Tentativa["r"]) => guardar([...feitas, { r: como, c: (como === "azul" ? ateOAzul : completo) ?? 0, v: como === "boa" ? pv ?? 0 : 0 }]);
  const gasto = feitas.reduce((s, f) => s + f.c, 0), saldo = feitas.reduce((s, f) => s + f.v, 0) - gasto, boas = feitas.filter((f) => f.r === "boa").length;
  return (
    <section className="par">
      <div className="bloco">
        <h2>{tr("Compensa?")}</h2>
        <div className="ce-campos">
          <label className="campo"><span className="rotulo">{tr("Preço da base, em Exalted")}</span><input className="entrada" inputMode="decimal" value={base} onChange={(e) => setBase(e.target.value)} /></label>
          <label className="campo"><span className="rotulo">{tr("Venda da peça pronta, em Exalted")}</span><input className="entrada" inputMode="decimal" value={venda} onChange={(e) => setVenda(e.target.value)} /></label>
        </div>
        <div className="acoes">
          {r.trade_base && <LinkTrade className="botao" href={r.trade_base}>{tr("Preço da base ↗")}</LinkTrade>}
          {prontas && <LinkTrade className="botao" href={prontas}>{tr("Peças prontas ↗")}</LinkTrade>}
        </div>
        <p className="ce-empate" aria-live="polite">{!pronta ? tr("Veja os dois preços no trade e anote aqui para fazer a conta.")
          : cabem < 1 ? tr("Não compensa: uma tentativa completa custa mais do que a venda.")
            : cabem === 1 ? tr("Só empata se der certo de primeira.")
              : tr("Precisa dar certo pelo menos 1 vez em {0} tentativas completas para não perder.", num(cabem))}</p>
        {completo !== null && <dl className="numeros">
          {ateOAzul !== null && <div><dt>{tr("Se parar no azul")}</dt><dd>{numeroDoPreco(ateOAzul)}<small>{tr("Exalted, com a base")}</small></dd></div>}
          <div><dt>{tr("Se for até o fim")}</dt><dd>{numeroDoPreco(completo)}<small>{tr("Exalted, com a base")}</small></dd></div>
        </dl>}
      </div>
      <div className="bloco">
        <h2>{tr("Suas tentativas")}</h2>
        <p className="regra">{pronta ? tr("Anote como cada uma terminou. Com o tempo, a sua taxa real mostra se vale continuar.") : tr("Preencha os dois preços para anotar as tentativas.")}</p>
        <div className="acoes">
          {azul !== null && <button className="botao" disabled={!pronta} onClick={() => anotar("azul")}>{tr("Parei no azul")}</button>}
          <button className="botao" disabled={!pronta} onClick={() => anotar("ruim")}>{tr("Fui até o fim, não vendeu")}</button>
          <button className="botao solido" disabled={!pronta} onClick={() => anotar("boa")}>{tr("Deu certo")}</button>
        </div>
        {feitas.length > 0 && <>
          <dl className="numeros">
            <div><dt>{tr("Deram certo")}</dt><dd>{tr("{0} de {1}", boas, feitas.length)}</dd></div>
            <div><dt>{saldo < 0 ? tr("Prejuízo até agora") : tr("Lucro até agora")}</dt><dd className={saldo < 0 ? "sit-erro" : "sit-ok"}>{numeroDoPreco(Math.abs(saldo))}<small>{tr("Exalted. Gastou {0}", numeroDoPreco(gasto))}</small></dd></div>
          </dl>
          {feitas.length < 10 && <p className="regra">{tr("Ainda são poucas tentativas para confiar na taxa.")}</p>}
          <div className="acoes"><button className="botao" onClick={() => guardar(feitas.slice(0, -1))}>{tr("Desfazer a última")}</button></div>
        </>}
      </div>
    </section>
  );
}
