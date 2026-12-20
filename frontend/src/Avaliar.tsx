import { useEffect, useRef, useState } from "react";
import type { ItemAVender, Venda } from "./tipos";
import { dataHora, num, preco as numeroDoPreco } from "./formato";
import { Arte, LinkTrade, RARIDADE, comArtigo, corDoGanho, enviar, pctComSinal } from "./base";
import { useAtalho } from "./Ajustes";
import { telaDoEndereco } from "./telas";
import { AvisosDaLeitura, Colar, QuantoCadaModRende, TabelaDaTroca, porqueDaTroca, type Resultado } from "./Simulacao";

export interface Avaliacao {
  item: { nome: string; nome_pt?: string; base: string; base_pt?: string; raridade: string; corrompido: boolean; mods: string[]; quantidade?: number; avulso?: boolean };
  simulacao: Resultado | null;
  preco: { divine: number; exalted: number; cada?: number; fraco: boolean; anuncios: number | null; variacao_7d: number | null; atualizado_em: string } | null;
  sem_preco: string | null;
  trade: string | null;
  sinais: string[];  // por que pode valer, mesmo sem servir na build
  decisao: "usa" | "arruma" | "vende" | "ver_preco" | "vale" | "deixa";
}

const VENDE_DE = 5;
const lerVendeDe = () => { const v = Number(localStorage.getItem("vende-de") ?? VENDE_DE); return v >= 0 ? v : VENDE_DE; };

/** A avaliação da vez. Fica fora da tela porque o atalho do jogo também a dispara, de qualquer aba. */
export function useAvaliacao(build: string | undefined, versao: string) {
  const [texto, setTexto] = useState<string | null>(null);
  const [r, setR] = useState<Avaliacao | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [posto, setPosto] = useState<string | null>(null);  // id deste item em "Pra vender", se ele já entrou
  const vez = useRef(0);
  const avaliar = async (t: string | null) => {
    const minha = ++vez.current;
    if (t !== texto) setPosto(null);
    setTexto(t); setErro(null);
    if (!t) { setR(null); setOcupado(false); return; }
    if (!build) { setR(null); setOcupado(false); setErro("Salve uma build no PoB2 primeiro: é com ela que o item é comparado."); return; }
    setOcupado(true);
    try {
      const nova = await enviar<Avaliacao>("/api/avaliar", { build, texto: t, vende_de: lerVendeDe() });
      if (minha === vez.current) setR(nova);
    } catch (e) {
      if (minha === vez.current) { setR(null); setErro(e instanceof Error ? e.message : "O servidor do painel não respondeu."); }
    }
    if (minha === vez.current) setOcupado(false);
  };
  // a build mudou: o veredito era da anterior
  useEffect(() => { if (texto) avaliar(texto); }, [build, versao]);
  const doJogo = (t: string | null) => {
    if (t) { avaliar(t); return; }
    avaliar(null);
    setErro("O que está copiado não é um item. No jogo, passe o mouse na peça, aperte Ctrl+C e depois o atalho.");
  };
  return { texto, r, erro, ocupado, avaliar, doJogo, posto, setPosto, build };
}
export type AvaliacaoDaVez = ReturnType<typeof useAvaliacao>;

export const emExalted = (v: number) => `${numeroDoPreco(v)} Exalted`;
export const emDivine = (v: number, taxa: number | null | undefined) => (taxa ? `${numeroDoPreco(v / taxa)} Divine` : "");

const PLACA: Record<Avaliacao["decisao"], string> = { usa: "Usa", arruma: "Usa, mas arruma antes", vende: "Vende", ver_preco: "Vê o preço", vale: "Vale", deixa: "Deixa" };

/** De onde saiu o preço e quanto dá para confiar nele. */
function fonteDoPreco(p: NonNullable<Avaliacao["preco"]>): string {
  const quantos = p.anuncios ? `, ${num(p.anuncios)} anúncios` : "";
  return `${numeroDoPreco(p.divine)} Divine${quantos} no poe.ninja em ${dataHora(p.atualizado_em)}`;
}

function porque(a: Avaliacao): string {
  if (a.item.avulso) {
    const n = a.item.quantidade ?? 1;
    if (!a.preco) return `${(a.sem_preco ?? "Sem preço de referência agora").replace(/\.$/, "")}. Veja por quanto trocam no trade.`;
    if (a.preco.fraco) return "Pouca gente negociou este item, e o preço do poe.ninja pode estar longe do real. Confira no trade antes de vender.";
    return n > 1 ? `Cada um sai por ${emExalted(a.preco.cada ?? a.preco.exalted)}, e você tem ${num(n)}.` : "Não entra na conta da build: é só o preço de troca.";
  }
  const s = a.simulacao;
  if (s && (a.decisao === "usa" || a.decisao === "arruma")) return porqueDaTroca(s);
  const naBuild = !s ? "Este tipo de item não entra na conta da build."
    : s.veredito.id === "igual" ? "Na sua build quase não muda nada." : "Na sua build ele piora.";
  if (a.decisao === "vende") return `${naBuild} Mas vale ${emExalted(a.preco!.exalted)}, então separe para vender.`;
  if (a.preco?.fraco && a.decisao === "ver_preco") return `${naBuild} Tem poucos anúncios, e o preço do poe.ninja pode estar longe do real. Confira no trade antes de vender.`;
  if (a.preco) return `${naBuild} E vale só ${emExalted(a.preco.exalted)}.`;
  if (a.decisao === "ver_preco") {
    if (a.item.raridade === "MAGIC" || a.item.raridade === "NORMAL") return `${naBuild} Mas pode valer para quem cria itens: veja por quanto anunciam parecidos.`;
    return a.item.raridade === "UNIQUE" ? `${naBuild} ${(a.sem_preco ?? "Sem preço de referência agora").replace(/\.$/, "")}. Veja no trade antes de largar.`
      : `${naBuild} Raro não tem preço de referência: veja por quanto anunciam parecidos antes de largar.`;
  }
  return naBuild;
}

export function TelaAvaliar({ vez, venda, setVenda }: { vez: AvaliacaoDaVez; venda: Venda | null; setVenda: (v: Venda) => void }) {
  const { r, erro, ocupado, avaliar, build } = vez;
  // enquanto esta tela está aberta, copiar no jogo já avalia; o motor e os preços carregam antes do primeiro item
  useEffect(() => {
    const aberta = new EventSource("/api/atalho/tela" + (build ? `?build=${encodeURIComponent(build)}` : ""));
    return () => aberta.close();
  }, [build]);
  if (!r) return <SemItem vez={vez} venda={venda} setVenda={setVenda} />;
  const { item, simulacao: s, preco } = r;
  const forte = r.decisao !== "deixa" && r.decisao !== "vale";
  const doSlot = s ? comArtigo(s.slot).replace(/^(o|a|os|as) /, "d$1 ") : "";
  return (
    <>
      <section className="grade avaliar" aria-busy={ocupado}>
        <div className={"bloco peca " + (RARIDADE[item.raridade] ?? "normal")}>
          <div className="arte-grande">
            <Arte key={item.base + item.nome} src={`/api/icone/item?${new URLSearchParams({ base: item.base, nome: item.nome, raridade: item.raridade })}`} alternativa="sem imagem" />
          </div>
          <h2>{(item.quantidade ?? 1) > 1 ? `${num(item.quantidade!)}x ` : ""}{item.nome_pt ?? item.nome}</h2>
          {(item.base_pt ?? item.base) !== (item.nome_pt ?? item.nome) && <p className="sub">{item.base_pt ?? item.base}</p>}
          <ul className="mods">{item.mods.map((m, i) => <li key={i}><span>{m}</span></li>)}{item.corrompido && <li><span className="sit-erro">Corrompido</span></li>}</ul>
        </div>
        <div className="bloco resultado" aria-live="polite">
          <h1 className={"placa entra" + (r.decisao === "arruma" || r.decisao === "vale" ? " media" : "") + (forte ? "" : " neutra")} key={vez.texto}>{r.decisao === "vale" ? `Vale ${emExalted(preco!.exalted)}` : PLACA[r.decisao]}</h1>
          <p className="porque">{porque(r)}</p>
          <dl className="numeros">
            {s && <div><dt>Dano</dt><dd className={corDoGanho(s.veredito.dano)}>{pctComSinal(s.veredito.dano)}</dd></div>}
            {s && <div><dt>Vida efetiva</dt><dd className={corDoGanho(s.veredito.vida)}>{pctComSinal(s.veredito.vida)}</dd></div>}
            <div>
              <dt>Preço</dt>
              {preco ? <dd>{emExalted(preco.exalted)}<small>{fonteDoPreco(preco)}</small></dd>
                : <dd className="sit-neutra">sem preço<small>{r.sem_preco ?? "depende dos mods: veja os parecidos no trade"}</small></dd>}
            </div>
          </dl>
          {r.sinais.length > 0 && <div className="sinais"><h3>Por que pode valer</h3><ul className="mods">{r.sinais.map((t) => <li key={t}><span>{t}</span></li>)}</ul></div>}
          {s && <AvisosDaLeitura r={s} />}
          <div className="acoes">
            {r.trade && <LinkTrade className="botao" href={r.trade}>Ver parecidos no trade ↗</LinkTrade>}
            <Separar key={vez.texto} a={r} vez={vez} venda={venda} setVenda={setVenda} />
          </div>
          {s && (
            <div className="par unica">
              <div><h3>O que muda no lugar {doSlot}</h3><TabelaDaTroca r={s} /></div>
              <QuantoCadaModRende r={s} />
            </div>
          )}
        </div>
      </section>
      <section className="par">
        <div className="bloco"><h2>Avaliar outro</h2><Colar key={vez.texto} rotulo="Cole o próximo item" acao="Avaliar" ocupado={ocupado} erro={erro} enviar={avaliar} regra="O cálculo começa ao colar." /></div>
        <PraVender a={r} venda={venda} setVenda={setVenda} reavaliar={() => avaliar(vez.texto)} />
      </section>
    </>
  );
}

function SemItem({ vez, venda, setVenda }: { vez: AvaliacaoDaVez; venda: Venda | null; setVenda: (v: Venda) => void }) {
  const [atalho] = useAtalho();
  const comAtalho = atalho?.disponivel && atalho.ligado;
  return (
    <section className="grade">
      <div className="bloco">
        <h1 className="titulo">{vez.ocupado ? "Avaliando o item…" : "Usa, vende ou deixa?"}</h1>
        {vez.ocupado ? <div className="esqueleto" style={{ height: 220, marginTop: 20 }} aria-busy="true" /> : <>
          {comAtalho && (
            <ol className="passos-do-atalho">
              <li><span>No jogo, passe o mouse na peça e aperte <kbd>Ctrl+C</kbd></span></li>
              {!atalho.direto && <li><span>Aperte <kbd>{atalho.tecla}</kbd></span></li>}
              <li><span>A resposta aparece aqui, sem você sair do jogo</span></li>
            </ol>
          )}
          {comAtalho && atalho.direto && <p className="regra">Com o painel em outra tela, aperte também <kbd>{atalho.tecla}</kbd>.</p>}
          <Colar rotulo={comAtalho ? "Ou cole o item aqui" : "Cole o item aqui"} acao="Avaliar" ocupado={false} erro={vez.erro} enviar={vez.avaliar}
            regra="O painel testa o item na sua build e procura o preço. Vale também para moeda, runa, essência, gema e tabuleta." />
        </>}
      </div>
      <PraVender a={null} venda={venda} setVenda={setVenda} />
    </section>
  );
}

/** Põe o item em "Pra vender": com o preço do poe.ninja ou com o que o jogador viu. */
function Separar({ a, vez: { posto, setPosto }, venda, setVenda }: { a: Avaliacao; vez: AvaliacaoDaVez; venda: Venda | null; setVenda: (v: Venda) => void }) {
  const [valor, setValor] = useState("");
  const [moeda, setMoeda] = useState<"exalted" | "divine">("exalted");
  const [erro, setErro] = useState<string | null>(null);
  const campo = useRef<HTMLInputElement>(null);
  if (posto && venda?.itens.some((i) => i.id === posto)) return <button className="botao" disabled>Está em Pra vender</button>;
  const por = async (preco: number, emQual: "exalted" | "divine", origem: ItemAVender["origem"]) => {
    setErro(null);
    const { nome, base, raridade, nome_pt, quantidade = 1 } = a.item;
    const antes = new Set(venda?.itens.map((i) => i.id));
    try {
      const v = await enviar<Venda>("/api/venda", { nome, base, raridade, titulo: (quantidade > 1 ? `${num(quantidade)}x ` : "") + (nome_pt ?? nome), preco, moeda: emQual, origem });
      setVenda(v); setPosto(v.itens.find((i) => !antes.has(i.id))?.id ?? null);
    } catch (e) { setErro(e instanceof Error ? e.message : "Não deu para anotar."); }
  };
  const anotar = (e: React.FormEvent) => {
    e.preventDefault();
    const v = Number(valor.replace(/\./g, valor.includes(",") ? "" : ".").replace(",", "."));
    if (!(v > 0)) { campo.current?.focus(); return; }
    por(v, moeda, "voce");
  };
  return <>
    {a.preco ? <button className="botao" onClick={() => por(a.preco!.exalted, "exalted", "poe.ninja")}>Pôr em Pra vender</button> : (
      <form className="anotar" onSubmit={anotar}>
        <label htmlFor="preco-visto" className="rotulo">Preço que você viu</label>
        <input id="preco-visto" ref={campo} className="entrada" inputMode="decimal" value={valor} onChange={(e) => setValor(e.target.value)} />
        <select className="entrada" aria-label="Moeda" value={moeda} onChange={(e) => setMoeda(e.target.value as "exalted" | "divine")}>
          <option value="exalted">Exalted</option><option value="divine">Divine</option>
        </select>
        <button className="botao">Anotar</button>
      </form>
    )}
    {erro && <p className="sit-erro" role="alert">{erro}</p>}
  </>;
}

function PraVender({ a, venda, setVenda, reavaliar }: { a: Avaliacao | null; venda: Venda | null; setVenda: (v: Venda) => void; reavaliar?: () => void }) {
  const [vendeDe, setVendeDe] = useState(String(lerVendeDe()).replace(".", ","));
  const [erro, setErro] = useState(false);
  const tirar = async (id: string) => {
    try {
      const r = await fetch(`/api/venda/${encodeURIComponent(id)}`, { method: "DELETE" });
      if (!r.ok) throw new Error();
      setVenda(await r.json()); setErro(false);
    } catch { setErro(true); }
  };
  const guardar = () => {
    const v = Number(vendeDe.replace(",", "."));
    if (!(v >= 0) || vendeDe.trim() === "") { setVendeDe(String(lerVendeDe()).replace(".", ",")); return; }
    if (v === lerVendeDe()) return;
    localStorage.setItem("vende-de", String(v));
    reavaliar?.();
  };
  const compra = a?.preco && (a.decisao === "usa" || a.decisao === "arruma") ? a.preco.exalted : null;
  const sobra = compra !== null && venda ? venda.total - compra : 0;
  return (
    <div className="bloco">
      <h2>Pra vender</h2>
      {!venda || venda.itens.length === 0 ? (
        <p className="sub">Nada separado ainda. O que você puser aqui soma no rodapé, para saber quanto dá para gastar no próximo upgrade.</p>
      ) : <>
        <ul className="a-vender" style={{ marginTop: 12 }}>
          {venda.itens.map((i) => (
            <li key={i.id}>
              <Arte src={`/api/icone/item?${new URLSearchParams({ base: i.base, nome: i.nome, raridade: i.raridade })}`} alternativa={<span />} />
              <span>{i.titulo}<small>{i.origem === "voce" ? "preço anotado por você" : "preço do poe.ninja"}</small></span>
              <b>{emExalted(i.preco)}</b>
              <button className="fechar" aria-label={`Tirar ${i.titulo}`} onClick={() => tirar(i.id)}>✕</button>
            </li>
          ))}
        </ul>
        {compra !== null && (
          <p className="cuidado">{sobra >= 0 ? `Vendendo tudo, você compra ${a!.item.nome_pt ?? a!.item.nome} e sobram ${emExalted(sobra)}.`
            : `Faltam ${emExalted(-sobra)} para comprar ${a!.item.nome_pt ?? a!.item.nome}.`}</p>
        )}
      </>}
      {erro && <p className="sit-erro" role="alert">Não deu para tirar agora.</p>}
      <div className="anotar" style={{ marginTop: 18 }}>
        <label htmlFor="vende-de" className="rotulo">Dizer "Vende" a partir de</label>
        <input id="vende-de" className="entrada" inputMode="decimal" value={vendeDe} onChange={(e) => setVendeDe(e.target.value)} onBlur={guardar}
          onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />
        <span className="rotulo">Exalted</span>
      </div>
      <p className="regra" style={{ marginTop: 8 }}>É só uma anotação sua: o UpaBuild não anuncia nada.</p>
    </div>
  );
}

/** Barra fixa de baixo: quanto há para vender, o atalho e o caminho até a avaliação. */
export function BarraDaVenda({ venda, abrir }: { venda: Venda | null; abrir: () => void }) {
  const [atalho] = useAtalho();
  const naTela = telaDoEndereco() === "avaliar";
  const n = venda?.itens.length ?? 0;
  return (
    <footer className="barra-venda">
      <button className="total" onClick={abrir}>
        <b>{n ? emExalted(venda!.total) : "Nada pra vender"}</b>
        <span>{n ? `${emDivine(venda!.total, venda!.exalted_por_divine)} em ${n} ${n === 1 ? "item" : "itens"}` : "separe itens para somar"}</span>
      </button>
      {atalho?.disponivel && atalho.ligado && <span className="dica-atalho"><kbd>Ctrl+C</kbd> no item{naTela && atalho.direto ? "" : <>, depois <kbd>{atalho.tecla}</kbd></>}, sem sair do jogo</span>}
      <button className="acao" style={atalho?.disponivel && atalho.ligado ? undefined : { marginLeft: "auto" }} onClick={abrir}>Avaliar item</button>
    </footer>
  );
}
