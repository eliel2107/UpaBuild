import { useEffect, useState } from "react";
import { Encaixe, LinkTrade, buscar, enviar, pctComSinal } from "./base";
import { num, preco } from "./formato";
import { LOCAL, tr } from "./idioma";

type Situacao = "erro" | "atencao" | "neutra" | "ok";
interface Guia { tipo: "no" | "parte" | "fora"; dentro: number; total: number }
interface Alerta { tipo: "vida_cai" | "menos_regen" | "mais_mana" | "menos_vida" | "menos_golpe" | "falta"; v: number; de?: string }
interface Opcao {
  nome: string; pt?: string; icone?: string | null; efeitos?: string[]; linhas?: string[]; saem?: string[]; pontos?: number; slot?: string; n?: number;
  acao?: "tirar" | "por" | "trocar"; sai?: string | null; linhagem?: boolean; suporte?: boolean; custo?: number; ascendencia?: boolean;
  id?: number; caminho?: number[]; exalted?: number | null; url?: string; abre?: boolean;
  peca?: boolean; etapa?: string; arma?: boolean; gigante?: boolean;
  valor: number | null; dano: number | null; tipo: "medido" | "explicado"; guia?: Guia | null; alertas: Alerta[];
}
interface Aba { id: string; opcoes: Opcao[]; mais: Opcao[]; cabem?: number; usam?: string[] }
interface Medida { mana: number; dano: number; vida_s: number; segundos: number | null; falta: number; golpe: number }
interface Passo extends Medida { nome: string; pt?: string; acao: "passiva" | "tirar" | "runa"; guia?: Guia | null; slot?: string | null; n?: number | null; pontos: number }
interface Pacote { tipo: "mana" | "res"; hoje: Medida; linhas: Passo[] }
export interface NoPedido { id: number; caminho: number[] }
// eslint-disable-next-line @typescript-eslint/no-explicit-any
interface Problema { id: string; situacao: Situacao; numeros: any; abas: Aba[]; pacote?: Pacote | null; pendente?: boolean }
interface Resposta { skill: { nome: string; pt: string } | null; guia: string | null; luta: boolean; problemas: Problema[] }

const SINAL: Record<Situacao, string> = { erro: "✕", atencao: "▲", neutra: "●", ok: "✓" };
const dec = (v: number) => v.toLocaleString(LOCAL, { maximumFractionDigits: 1 }).replace("-", "−");
const comSinal = (v: number) => (v > 0 ? "+" : "") + dec(v);
const ELEMENTO: Record<string, string> = { fogo: tr("fogo"), gelo: tr("gelo"), raio: tr("raio") };
const ATRIBUTO: Record<string, string> = { forca: tr("força"), destreza: tr("destreza"), inteligencia: tr("inteligência") };
const GOLPE: Record<string, string> = { Physical: tr("físico"), Fire: tr("de fogo"), Cold: tr("de gelo"), Lightning: tr("de raio"), Chaos: tr("de caos") };
const ONDE: Record<string, string> = {
  "Weapon 1": tr("Na arma."), "Weapon 2": tr("Na mão secundária."), Helmet: tr("No elmo."), "Body Armour": tr("No peitoral."), Gloves: tr("Nas luvas."), Boots: tr("Nas botas."),
};
const NOME: Record<string, string> = {
  res: tr("Resistências"), mana: tr("Mana"), golpe: tr("Vida e golpe máximo"), atr: tr("Força, destreza e inteligência"),
  esp: tr("Espírito"), classe: tr("Recurso da classe"), dano: tr("Dano"),
};
const ABA: Record<string, string> = {
  pacote: tr("Pacote"), suportes: tr("Suportes"), passivas: tr("Passivas"), runas: tr("Runas"), skills: tr("Skills"), itens: tr("Peças do guia"), armas: tr("Outra mão"),
  gloria: tr("Glória"), frenesi: tr("Frenesi"), poder: tr("Cargas de poder"), resistencia: tr("Cargas de tolerância"), furia: tr("Fúria"), combo: tr("Combo"), valor: tr("Valor"),
};
const UNIDADE: Record<string, string> = { res: tr("Pontos"), mana: tr("Mana/s"), golpe: tr("Golpe"), atr: tr("Pontos"), esp: tr("Espírito"), classe: "", dano: "" };
const tempo = (s: number | null) => (s == null ? tr("não acaba") : tr("{0} s", num(s)));

function resumo(p: Problema): string {
  const n = p.numeros;
  if (p.id === "res") return p.situacao === "ok" ? tr("no limite") : Object.keys(ELEMENTO).filter((e) => n[e] < n.teto[e]).map((e) => `${ELEMENTO[e]} ${num(n[e])}%`).join(", ");
  if (p.id === "mana") return !n.por_uso && !n.gasta ? tr("a skill medida não gasta") : n.segundos == null ? tr("não acaba") : tr("acaba em {0} s de luta", num(n.segundos));
  if (p.id === "golpe") return tr("aguenta {0} {1}", num(n.golpe), GOLPE[n.fraco] ?? "");
  if (p.id === "atr") {
    const falta = Object.keys(ATRIBUTO).filter((a) => n[a].tem < n[a].pede);
    return falta.length ? falta.map((a) => tr("{0} {1} de {2}", ATRIBUTO[a], num(n[a].tem), num(n[a].pede))).join(", ") : tr("tudo atendido");
  }
  if (p.id === "esp") return n.livre >= 1 ? tr("{0} sem uso", num(n.livre)) : tr("todo em uso");
  if (p.id === "classe") return p.abas.map((a) => ABA[a.id] ?? a.id).join(", ");
  return tr("{0} por segundo", num(n.dano));
}

function Veredito({ p, skill }: { p: Problema; skill: string | null }) {
  const n = p.numeros;
  const cor = "sit-" + p.situacao;
  const Num = ({ v, r, c }: { v: string; r: string; c?: string }) => <div><strong className={c}>{v}</strong><span>{r}</span></div>;
  let titulo: React.ReactNode, nums: React.ReactNode, regra: string;
  if (p.id === "res") {
    titulo = p.situacao === "ok" ? tr("Fogo, gelo e raio estão no limite.") : <>{tr("Faltam")} <em className={cor}>{tr("{0} pontos", num(n.falta))}</em> {tr("de resistência para o limite.")}</>;
    nums = <>{Object.keys(ELEMENTO).map((e) => <Num key={e} v={num(n[e]) + "%"} r={ELEMENTO[e]} c={n[e] < n.teto[e] ? (n[e] < 20 ? "sit-erro" : "sit-atencao") : "sit-ok"} />)}<Num v={num(n.caos) + "%"} r={tr("caos (opcional)")} /></>;
    regra = tr("Cada ponto que falta é dano a mais que você toma daquele elemento.");
  } else if (p.id === "mana") {
    titulo = !n.por_uso && !n.gasta ? tr("{0} não gasta mana.", skill ?? tr("A skill medida")) : n.segundos == null ? tr("A mana não acaba usando a skill sem parar.") : <>{tr("Usando {0} sem parar, a mana", skill ?? tr("a skill"))} <em className={cor}>{tr("acaba em {0} segundos", num(n.segundos))}</em>.</>;
    nums = <><Num v={num(n.livre)} r={tr("mana livre")} /><Num v={num(n.por_uso)} r={tr("por uso")} /><Num v={dec(n.gasta) + "/s"} r={tr("gasta")} c="sit-erro" /><Num v={dec(n.volta) + "/s"} r={tr("recupera")} c="sit-ok" /></>;
    regra = tr("Conta: mana livre ÷ (gasto − recuperação), com a skill principal usada sem parar. Frascos não entram.");
  } else if (p.id === "golpe") {
    titulo = <>{tr("O golpe {0} mais forte que você aguenta é de", GOLPE[n.fraco] ?? "")} <em className={cor}>{num(n.golpe)}</em>.</>;
    nums = <><Num v={num(n.vida)} r={tr("vida")} />{Object.keys(GOLPE).map((g) => <Num key={g} v={num(n.golpes[g])} r={GOLPE[g]} c={g === n.fraco ? cor : undefined} />)}</>;
    regra = tr("Golpe máximo: o maior dano de um golpe só que você aguenta, conta do PoB2. O menor dos tipos é o que mata.");
  } else if (p.id === "atr") {
    const falta = Object.keys(ATRIBUTO).filter((a) => n[a].tem < n[a].pede);
    titulo = falta.length ? <>{falta.map((a) => <span key={a}><em className="sit-erro">{tr("{0} {1} de {2}", ATRIBUTO[a], num(n[a].tem), num(n[a].pede))}</em> </span>)}{tr(": alguma gema ou item fica desativado.")}</> : tr("Força, destreza e inteligência atendem tudo o que você usa.");
    nums = <>{Object.keys(ATRIBUTO).map((a) => <Num key={a} v={num(n[a].tem)} r={tr("{0}, pede {1}", ATRIBUTO[a], num(n[a].pede))} c={n[a].tem < n[a].pede ? "sit-erro" : undefined} />)}</>;
    regra = tr("Qualquer opção abaixo que cubra o que falta resolve sozinha.");
  } else if (p.id === "esp") {
    titulo = n.livre >= 1 ? <>{tr("Você tem")} <em className={cor}>{tr("{0} de espírito sem uso", num(n.livre))}</em>.</> : tr("Todo o seu espírito está em uso.");
    nums = <><Num v={num(n.espirito)} r={tr("espírito")} /><Num v={num(n.livre)} r={tr("sem uso")} c={n.livre >= 1 ? cor : undefined} /></>;
    regra = tr("Espírito liga skills que ficam ativas o tempo todo, como arautos e estandartes.");
  } else if (p.id === "classe") {
    titulo = tr("O que as suas skills juntam e gastam, e como ter mais.");
    nums = null;
    regra = tr("O PoB2 não calcula tudo destes recursos. O que ele não mede vem marcado como explicado, sem número.");
  } else {
    titulo = <>{tr("{0} de dano por segundo", num(n.dano))}{skill ? tr(" com {0}.", skill) : "."}</>;
    nums = <><Num v={num(n.dano)} r={tr("dano por segundo")} /><Num v={dec(n.usos)} r={tr("usos por segundo")} /></>;
    regra = tr("Referência: o que mais aumenta o dano sem trocar de peça.");
  }
  return (
    <div className="atr-veredito">
      <span className="rotulo">{NOME[p.id]}{(p.id === "mana" || p.id === "dano") && skill ? " · " + skill : ""}{(p.id === "mana" || p.id === "dano") && <> <button className="atr-ver" onClick={() => { location.hash = "personagem"; }}>{tr("Medir por outra skill")}</button></>}</span>
      <h2>{titulo}</h2>
      {nums && <div className="atr-nums">{nums}</div>}
      <p className="atr-regra">{regra}</p>
    </div>
  );
}

function seloDoGuia(g: Guia): [string, string] {
  if (g.tipo === "no") return ["no", tr("no guia")];
  if (g.tipo === "parte") return ["parte", tr("{0} de {1} no guia", g.dentro, g.total)];
  return ["fora", tr("fora do guia")];
}

function textoDoAlerta(a: Alerta): string {
  if (a.tipo === "vida_cai") return tr("a vida passa a cair {0} por segundo", dec(a.v));
  if (a.tipo === "menos_regen") return tr("a vida passa a voltar {0} a menos por segundo", dec(a.v));
  if (a.tipo === "mais_mana") return tr("gasta {0} de mana a mais por segundo", dec(a.v));
  if (a.tipo === "menos_vida") return tr("tira {0} de vida", num(a.v));
  if (a.tipo === "menos_golpe") return tr("baixa o golpe máximo em {0}", num(a.v));
  return ATRIBUTO[a.de ?? ""] ? tr("passa a faltar {0} de {1}", num(a.v), ATRIBUTO[a.de!]) : tr("passa a faltar {0}% de {1}", num(a.v), ELEMENTO[a.de ?? ""] ?? "");
}

function Linha({ o, melhor, verNo }: { o: Opcao; melhor: boolean; verNo: (n: NoPedido) => void }) {
  const [descricao, setDescricao] = useState<string | null | undefined>(undefined);
  const gema = o.icone !== undefined;
  const nome = o.arma && o.nome === "igual" ? tr("Outra arma igual à sua") : o.pt ?? o.nome;
  const titulo = o.acao === "tirar" ? tr("Tirar {0}", nome) : o.acao === "trocar" ? tr("Trocar {0} por {1}", o.sai ?? "", nome) : o.acao === "por" ? tr("Pôr {0}", nome) : nome;
  const notas: string[] = [];
  if (o.arma) notas.push(o.gigante ? tr("Na outra mão, com a passiva Giant's Blood, a {0} pontos.", o.pontos ?? 0) : tr("Na outra mão."));
  else if (o.pontos) notas.push(o.pontos === 1 ? tr("1 ponto.") : tr("{0} pontos.", o.pontos));
  if (o.slot) notas.push(ONDE[o.slot] ?? "");
  if (o.etapa) notas.push(tr("Do guia, etapa {0}.", o.etapa));
  if (o.abre) notas.push(tr("A peça precisa de um encaixe aberto."));
  if (o.custo) notas.push(tr("Reserva {0} de espírito.", num(o.custo)));
  if (gema && o.suporte) notas.push(tr("Suporte."));
  if (gema && o.pt && o.pt !== o.nome) notas.push(tr("No jogo: {0}.", o.nome));
  const efeitos = (o.efeitos ?? o.linhas ?? []).join(" · ");
  const explicar = gema && o.tipo === "explicado";
  const naArvore = o.id != null && o.caminho && o.caminho.length > 0 && (!o.arma || o.gigante);
  return (
    <div className={"atr-op" + (melhor ? " melhor" : "")}>
      <span className="q">
        {gema && <Encaixe nome={nome} icone={o.icone} suporte={!!o.acao || o.suporte} />}
        <span>
          <b>{titulo}</b>
          {o.linhagem && <span className="atr-etiqueta">{tr("linhagem")}</span>}
          {o.guia && !o.peca && <span className={"atr-guia " + seloDoGuia(o.guia)[0]}>{seloDoGuia(o.guia)[1]}</span>}
          {o.tipo === "explicado" && <span className="atr-tipo">{tr("explicado")}</span>}
          <small>{[...notas, efeitos].filter(Boolean).join(" ")}</small>
          {o.saem && o.saem.length > 0 && <small>{tr("Sai: {0}.", o.saem.join(", "))}</small>}
          {(o.url || naArvore) && (
            <small className="atr-acoes">
              {o.exalted != null && <span>{tr("Cerca de {0} Exalted.", preco(o.exalted))}</span>}
              {o.url && <LinkTrade href={o.url}>{tr("Ver no trade")}</LinkTrade>}
              {naArvore && <button className="atr-ver" onClick={() => verNo({ id: o.id!, caminho: o.caminho! })}>{tr("Ver na árvore")}</button>}
            </small>
          )}
          {explicar && descricao === undefined && <button className="atr-ver" onClick={() => { setDescricao(null); buscar<{ descricao: string | null }>("/api/atributos/gema?nome=" + encodeURIComponent(o.nome)).then((r) => setDescricao(r.descricao ?? "")).catch(() => setDescricao("")); }}>{tr("O que faz")}</button>}
          {descricao === null && <small>{tr("Buscando…")}</small>}
          {descricao != null && <small>{descricao || tr("Sem descrição disponível.")}</small>}
          {o.alertas.map((a, i) => <span key={i} className="atr-alerta">▲ {textoDoAlerta(a)}</span>)}
        </span>
      </span>
      <span className="v">{o.valor == null ? "—" : o.custo ? num(o.valor) : comSinal(o.valor)}</span>
      <span className={"v " + (o.dano == null ? "sit-neutra" : o.dano > 0.04 ? "sit-ok" : o.dano < -0.04 ? "sit-erro" : "sit-neutra")}>{o.dano == null ? "—" : pctComSinal(o.dano)}</span>
    </div>
  );
}

function TabelaDoPacote({ p }: { p: Pacote }) {
  const fim = p.linhas[p.linhas.length - 1];
  const ganho = p.hoje.dano > 0 ? (100 * (fim.dano - p.hoje.dano)) / p.hoje.dano : 0;
  const mana = p.tipo === "mana";
  const cor = (v: number) => (v < 0 ? "sit-erro" : "sit-ok");
  const Celulas = ({ m }: { m: Medida }) => mana
    ? <><td className={cor(m.mana)}>{comSinal(m.mana)}</td><td>{tempo(m.segundos)}</td><td>{num(m.dano)}</td><td className={cor(m.vida_s)}>{comSinal(m.vida_s)}</td></>
    : <><td className={m.falta >= 1 ? "sit-erro" : "sit-ok"}>{num(m.falta)}</td><td>{num(m.golpe)}</td><td>{num(m.dano)}</td></>;
  return (
    <>
      <p className="atr-conclusao">
        <span className="sit-ok">✓ {tr("{0} mudanças juntas:", p.linhas.length)}</span>{" "}
        {mana ? tr("a mana dura {0} em vez de {1}", tempo(fim.segundos), tempo(p.hoje.segundos))
          : fim.falta < 1 ? tr("as resistências chegam ao limite") : tr("faltam {0} pontos em vez de {1}", num(fim.falta), num(p.hoje.falta))}
        {Math.abs(ganho) >= 0.5 ? tr(", e o dano muda {0}.", pctComSinal(ganho)) : "."}
      </p>
      <table className="atr-pacote">
        <thead><tr><th scope="col">{tr("Passo")}</th>{mana && <th scope="col">{tr("Pontos")}</th>}
          {mana ? <><th scope="col">{tr("Mana/s")}</th><th scope="col">{tr("Dura")}</th><th scope="col">{tr("Dano")}</th><th scope="col">{tr("Vida/s")}</th></>
            : <><th scope="col">{tr("Falta")}</th><th scope="col">{tr("Golpe")}</th><th scope="col">{tr("Dano")}</th></>}</tr></thead>
        <tbody>
          <tr><th scope="row">{tr("Hoje")}</th>{mana && <td>0</td>}<Celulas m={p.hoje} /></tr>
          {p.linhas.map((l, i) => (
            <tr key={i} className={i === p.linhas.length - 1 ? "final" : undefined}>
              <th scope="row">+ {l.acao === "tirar" ? tr("tirar {0}", l.nome) : l.pt ?? l.nome}{l.slot ? " " + (ONDE[l.slot] ?? "").toLowerCase().replace(".", "") : ""}
                {l.guia && <span className={"atr-guia " + seloDoGuia(l.guia)[0]}>{seloDoGuia(l.guia)[1]}</span>}</th>
              {mana && <td>{l.pontos}</td>}<Celulas m={l} />
            </tr>
          ))}
        </tbody>
      </table>
      <p className="atr-regra">{mana ? tr("Medido junto, um passo depois do outro. Vida/s é a regeneração menos o custo que passa para a vida.")
        : tr("Medido junto, uma runa por peça. Falta: a soma do que falta em fogo, gelo e raio para o limite.")}</p>
    </>
  );
}

function Solucoes({ p, aba, verNo }: { p: Problema; aba: Aba | "pacote"; verNo: (n: NoPedido) => void }) {
  if (aba === "pacote") return p.pacote ? <TabelaDoPacote p={p.pacote} /> : null;
  if (!aba.opcoes.length && !aba.mais.length) return <p className="atr-vazio">{tr("Nada aqui muda este ponto de forma que valha a pena.")}</p>;
  const explicada = aba.opcoes.length > 0 && aba.opcoes.every((o) => o.valor == null);
  return (
    <>
      {aba.usam && <p className="atr-conclusao">{tr("Usado por: {0}.", aba.usam.join(", "))}</p>}
      {aba.cabem != null && <p className="atr-conclusao">{tr("{0} skills cabem no espírito livre. O PoB2 só dá número para algumas; as outras dependem de situações que ele não mede.", aba.cabem)}</p>}
      <div className="atr-cab"><span>{ABA[aba.id] ?? aba.id}</span><span>{explicada ? "" : aba.id === "skills" ? tr("Custo") : UNIDADE[p.id]}</span><span>{tr("Dano")}</span></div>
      {aba.id === "itens" && <p className="atr-conclusao">{tr("As peças que o guia usa, medidas no lugar das suas. Servem de alvo para o que procurar.")}</p>}
      {aba.opcoes.map((o, i) => <Linha key={o.nome + i} o={o} verNo={verNo} melhor={i === 0 && o.tipo === "medido" && !o.alertas.length && p.situacao !== "ok" && p.id !== "dano"} />)}
      {aba.mais.length > 0 && (
        <details className="atr-mais"><summary>{tr("Mais {0}", aba.mais.length)}</summary>{aba.mais.map((o, i) => <Linha key={o.nome + i} o={o} verNo={verNo} melhor={false} />)}</details>
      )}
    </>
  );
}

export function TelaAtributos({ build, versao, verNo }: { build: string; versao: string; verNo: (n: NoPedido) => void }) {
  const [luta, setLuta] = useState(false);
  const [r, setR] = useState<Resposta | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [atual, setAtual] = useState<string | null>(null);
  const [aba, setAba] = useState<string | null>(null);
  useEffect(() => {
    let vivo = true;
    setR(null); setErro(null);
    // primeiro o que é rápido de medir; as soluções de mana e de espírito chegam depois, uma por vez
    (async () => {
      try {
        const x = await enviar<Resposta>("/api/atributos", { build, luta });
        if (!vivo) return;
        setR(x);
        for (const p of x.problemas.filter((q) => q.pendente)) {
          const parte = await enviar<{ problema: Problema }>("/api/atributos", { build, luta, parte: p.id }).catch(() => ({ problema: { ...p, pendente: false } }));
          if (!vivo) return;
          setR((atual) => atual && { ...atual, problemas: atual.problemas.map((q) => (q.id === parte.problema.id ? parte.problema : q)) });
        }
      } catch (e) { if (vivo) setErro((e as Error).message); }
    })();
    return () => { vivo = false; };
  }, [build, versao, luta]);
  const modo = (
    <div className="segmentos atr-modo" role="group" aria-label={tr("Situação medida")}>
      <button aria-pressed={!luta} onClick={() => setLuta(false)}>{tr("Parado")}</button>
      <button aria-pressed={luta} onClick={() => setLuta(true)} title={tr("Fúria cheia e os bônus de quem acabou de matar, de acertar e de levar golpe.")}>{tr("Em luta")}</button>
    </div>
  );

  if (erro) return <p className="aviso" role="alert"><b>{tr("Não deu para medir.")}</b> {erro}</p>;
  if (!r) return (
    <section className="atributos" aria-busy="true">
      <header className="atr-topo"><h1 className="titulo">{tr("Atributos")}</h1><p className="sub">{tr("Medindo a build no PoB2. Na primeira vez leva alguns segundos.")}</p>{modo}</header>
      <div className="atr-corpo"><div className="esqueleto" /><div className="esqueleto" /></div>
    </section>
  );
  const p = r.problemas.find((x) => x.id === atual) ?? r.problemas[0];
  const nomes = [...(p.pacote ? ["pacote"] : []), ...p.abas.map((a) => a.id)];
  const escolhida = aba && nomes.includes(aba) ? aba : nomes[0];
  const dados = escolhida === "pacote" ? "pacote" as const : p.abas.find((a) => a.id === escolhida);
  let ordem = 0;
  return (
    <section className="atributos">
      <header className="atr-topo">
        <h1 className="titulo">{tr("Atributos")}</h1>
        <p className="sub">{tr("Os pontos fracos da build e o que resolve cada um, medido no PoB2.")}{r.guia ? " " + tr("Comparado com o guia {0}.", r.guia) : ""}</p>
        {modo}
      </header>
      <div className="atr-corpo">
        <div className="atr-lista" role="group" aria-label={tr("Problemas, do mais urgente ao menos")}>
          {r.problemas.map((x) => {
            const urgente = x.situacao === "erro" || x.situacao === "atencao";
            if (urgente) ordem += 1;
            return (
              <button key={x.id} aria-pressed={x.id === p.id} onClick={() => { setAtual(x.id); setAba(null); }}>
                <b>{NOME[x.id]}</b><span className="ord">{urgente ? tr("{0}º", ordem) : ""}</span>
                <small className={"sit-" + x.situacao}>{SINAL[x.situacao]} {resumo(x)}</small>
              </button>
            );
          })}
        </div>
        <section className="atr-detalhe" aria-live="polite">
          <Veredito p={p} skill={r.skill?.pt ?? null} />
          {nomes.length > 0 && (
            <div className="atr-abas" role="tablist">
              {nomes.map((n) => <button key={n} role="tab" aria-selected={n === escolhida} onClick={() => setAba(n)}>{ABA[n] ?? n}</button>)}
            </div>
          )}
          <div className="atr-solucoes" key={p.id + escolhida}>
            {p.pendente ? <p className="atr-vazio" aria-busy="true">{tr("Medindo as soluções no PoB2…")}</p> : dados ? <Solucoes p={p} aba={dados} verNo={verNo} /> : <p className="atr-vazio">{tr("Nada a sugerir aqui.")}</p>}
          </div>
          <div className="atr-legenda">
            <span>{tr("Em ordem de urgência.")}</span>
            {r.guia && <><span className="atr-guia no">{tr("no guia")}</span><span className="atr-guia fora">{tr("fora do guia")}</span></>}
            <span className="atr-tipo">{tr("explicado")}</span><span>{tr("sem selo: medido no PoB2")}</span>
          </div>
        </section>
      </div>
    </section>
  );
}
