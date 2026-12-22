import { SuportesRecomendados } from "./Personagem";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Item, Painel } from "./tipos";
import type { ArvoreDados, ArvoreDoGuia, NoArvore } from "./Arvore";
import { pontosTexto } from "./Arvore";
import { emExalted } from "./Avaliar";
import { CamposDePreco, frasePreco, useOrcamento } from "./busca";
import { Arte, ArteDaPeca, Encaixe, LinkTrade, RESISTENCIAS, buscar, comArtigo, corDoGanho, enviar, nomeDoItem, pctComSinal } from "./base";
import { classe } from "./formato";
import { LOCAL, tr } from "./idioma";
import { LUGARES } from "./lugares";
import { IconeDoNo, MiniArvore, useArte } from "./MiniArvore";
import type { ArteCarregada } from "./Arvore";

interface Contagem { ascendencia: [number, number]; passivas: [number, number]; pct: number; skills: [number, number]; suportes: [number, number]; sobram: number }
interface EtapaDoGuia { nome: string; nivel: number | null; nos: number[]; sets: Record<string, number>; tem: Contagem }
export interface Guia {
  origem: "arquivo" | "codigo"; titulo: string; original: string; autor: string; link: string | null; notas: string; classe: string; fora: number; feitos: string[]; id: string;
  outra_classe: boolean; principal: string | null; principal_pt: string | null; skills: { nome: string; pt: string }[];
  outra_ascendencia: { nome: string; minha: string | null; etapas: { nome: string; efeitos: string[] }[][] } | null;
  etapas: EtapaDoGuia[]; proxima: number; livres: number;
}
interface Guardada { id: string; titulo: string; original: string; autor: string; classe: string; link: string | null; etapas: number; seguem: string[] }
interface Personagem { arquivo: string; nome: string; classe: string; nivel: number }
export interface Guardadas { builds: Guardada[]; personagens: Personagem[] }
interface Resposta { guia: Guia | null; nova?: { id: string; ligada: string | null } }
interface Rotulos { unico: boolean; nome: string | null; base_pt: string; nome_en: string; base: string }
interface Alternativa extends Rotulos { dano: number; vida: number; resistencias: Record<string, number>; preco: number; trade: string | null }
interface GemaDoGuia { nome: string; pt: string; icone: string | null; tem: boolean; grupo: number | null; descricao: string | null; suportes: SuporteDoGuia[] }
interface SuporteDoGuia { nome: string; pt: string; icone: string | null; tem: boolean; descricao: string | null; fora: boolean }
interface PassoBase { id: string; dano: number | null; vida: number | null; espera: "pontos" | "nivel" | "atributos" | null }
export interface PassoDeNo extends PassoBase { tipo: "no"; nome: string; nos: number[]; alvo: number; pontos: number; asc: boolean; set: number; efeitos: string[] }
type PecaDoCinto = PassoDeItem & { efeito: string[] };
interface PassoDeItem extends PassoBase {
  tipo: "item"; slot: string; item: Rotulos; nivel: number; liga: boolean; resistencias: Record<string, number>; falta: { atributo: string; pede: number; tem: number }[];
  nos: number[] | null; alvo: number | null; arma_junto: Rotulos | null; mods: string[]; por_mod: { mod: string; dano: number; vida: number }[];
  preco: number | null; trade: string | null; alternativas: Alternativa[]; igual?: boolean;
  /** Peça rara: os mods que o trade sabe filtrar, do que mais rende ao que menos rende. */
  procurar: { id: string; texto: string; minimo: number; dano: number; vida: number }[];
}
interface PassoDeSkill extends PassoBase { tipo: "skill"; motivo: "principal" | "suportes" | "faltam"; gemas: GemaDoGuia[] }
export type Passo = PassoDeNo | PassoDeItem | PassoDeSkill;
interface Medida {
  nome: string; passou: boolean; passos: Passo[]; nao_copiar: PassoDeItem[]; skills: GemaDoGuia[]; sem_efeito: number; depois: number; livres: number; sem_dano: boolean;
  /** Peças do guia sem conta (iguais às do jogador ou que não dá para comparar) e as armas do set II. */
  outras?: PassoDeItem[]; set2?: PassoDeItem[];
  /** Frascos e patuás da etapa. Nulo: a build foi guardada antes de o painel ler essa parte. */
  cinto?: PecaDoCinto[] | null;
}

const ROMANO = ["", "I", "II", "III"];
const lista = new Intl.ListFormat(LOCAL);
const PAGINAS = { mobalytics: "https://mobalytics.gg/poe-2/builds", ninja: "https://poe.ninja/poe2/builds" };
const NOME_DO_ATRIBUTO: Record<string, string> = { Str: tr("Força"), Dex: tr("Destreza"), Int: tr("Inteligência") };
const PECA: Record<string, string> = {
  "Weapon 1": tr("Arma"), "Weapon 2": tr("Mão secundária"), Helmet: tr("Elmo"), "Body Armour": tr("Peitoral"), Gloves: tr("Luvas"), Boots: tr("Botas"), Belt: tr("Cinto"),
  Amulet: tr("Amuleto"), "Ring 1": tr("Anel 1"), "Ring 2": tr("Anel 2"),
  "Flask 1": tr("Frasco 1"), "Flask 2": tr("Frasco 2"), "Charm 1": tr("Patuá 1"), "Charm 2": tr("Patuá 2"), "Charm 3": tr("Patuá 3"),
};
const primeira = (t: string) => t[0].toUpperCase() + t.slice(1);
const nomeDaPeca = (i: Rotulos) => i.nome ?? i.base_pt;
const semAcentoNumero = (m: string) => m.replace(/[\d.,]+/g, "#");
const queCaem = (r: Record<string, number>) => RESISTENCIAS.filter((x) => (r[x.stat] ?? 0) <= -5).map((x) => tr("{0}% de resistência a {1}", -r[x.stat], x.nome.toLowerCase()));

/** A build que o jogador segue. Fica na casca do app porque a árvore também a usa. */
export function useGuia(build: string | undefined, versao: string, aberta: boolean, setArvore: (a: ArvoreDados) => void) {
  const [g, setG] = useState<Guia | null | undefined>(undefined);  // undefined = ainda não sei
  const [etapa, setEtapaCrua] = useState<number | null>(null);  // null = a próxima do jogador
  const [medida, setMedida] = useState<{ etapa: number; principal: string | null; d: Medida } | null>(null);
  const [passo, setPasso] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [erroDaMedida, setErroDaMedida] = useState<string | null>(null);
  const [medindo, setMedindo] = useState(false);
  const [guardadas, setGuardadas] = useState<Guardadas | null>(null);
  const [nova, setNova] = useState<Resposta["nova"] | null>(null);  // a build que acabou de chegar

  useEffect(() => { setG(undefined); setEtapaCrua(null); setMedida(null); setPasso(null); setErro(null); setNova(null); }, [build]);
  const lerGuardadas = () => buscar<Guardadas>("/api/guia/lista").then(setGuardadas).catch(() => {});
  useEffect(() => { if (aberta) lerGuardadas(); }, [aberta, build, versao]);
  useEffect(() => {
    if (!build) return;
    let vivo = true;
    buscar<{ guia: Guia | null }>(`/api/guia?build=${encodeURIComponent(build)}`)
      .then((r) => vivo && setG(r.guia)).catch(() => vivo && setG((antes) => antes ?? null));
    return () => { vivo = false; };
  }, [build, versao]);

  const [vezes, setVezes] = useState(0);  // builds adicionadas ou trocadas: cada uma pede medição nova, mesmo que o resto fique igual
  const qual = g ? Math.min(etapa ?? g.proxima, g.etapas.length - 1) : 0;
  const principal = g?.principal ?? null, tem = !!g;
  // os passos só são medidos com a tela ou a árvore do guia aberta; enquanto remede, os anteriores continuam à vista
  useEffect(() => {
    if (!build || !tem || !aberta) return;
    let vivo = true;
    setMedindo(true); setErroDaMedida(null);
    fetch(`/api/guia/etapa?build=${encodeURIComponent(build)}&i=${qual}`).then(async (r) => {
      const d = await r.json();
      if (!vivo) return;
      if (r.ok) setMedida({ etapa: qual, principal, d }); else setErroDaMedida(typeof d.detail === "string" ? d.detail : tr("Não deu para medir esta etapa."));
    }).catch(() => vivo && setErroDaMedida(tr("O servidor do painel não respondeu."))).finally(() => vivo && setMedindo(false));
    return () => { vivo = false; };
  }, [build, versao, qual, principal, tem, aberta, vezes]);

  const fazer = useCallback(async (acao: () => Promise<Resposta>) => {
    setOcupado(true); setErro(null);
    try { const r = await acao(); setG(r.guia); if (r.nova) setNova(r.nova); return true; } catch (e) { setErro(e instanceof Error ? e.message : tr("Não deu certo.")); return false; } finally { setOcupado(false); }
  }, []);
  const novo = async (acao: () => Promise<Resposta>) => { if (await fazer(acao)) { setEtapaCrua(null); setMedida(null); setVezes((n) => n + 1); setPasso(null); lerGuardadas(); return true; } return false; };
  const mexer = async (acao: () => Promise<unknown>) => {
    setOcupado(true); setErro(null);
    try { await acao(); } catch (e) { setErro(e instanceof Error ? e.message : tr("Não deu certo.")); }
    await lerGuardadas();
    setOcupado(false);
  };
  const marcar = async (nos: number[]) => {
    setOcupado(true); setErro(null);
    try { setArvore(await enviar<ArvoreDados>("/api/guia/passivas", { build, etapa: qual, nos })); setPasso(null); }
    catch (e) { setErro(e instanceof Error ? e.message : tr("O painel não conseguiu gravar.")); }
    setOcupado(false);
  };
  const d = medida && medida.etapa === qual && medida.principal === principal ? medida.d : null;
  const passos = d?.passos ?? [];
  const feitos = new Set(g?.feitos);
  return {
    g, d, passos, feitos, etapa: qual, medindo, ocupado, erro, erroDaMedida,
    passo: passos.find((p) => p.id === passo) ?? passos.find((p) => !feitos.has(p.id)) ?? passos[0] ?? null,
    escolhido: passos.find((p) => p.id === passo) ?? null,
    setPasso, setEtapa: (i: number) => { setEtapaCrua(i); setPasso(null); },
    porCodigo: (codigo: string) => novo(() => enviar("/api/guia", { build, codigo })),
    porBaixado: (baixado: string) => novo(() => enviar("/api/guia", { build, baixado })),
    porArquivo: (f: File) => novo(async () => {
      const r = await fetch(`/api/guia/arquivo?${new URLSearchParams({ build: build ?? "", nome: f.name })}`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: f });
      const x = await r.json();
      if (!r.ok) throw new Error(typeof x.detail === "string" ? x.detail : tr("Não consegui ler esse arquivo."));
      return x;
    }),
    build, guardadas, nova, esquecerNova: () => setNova(null),
    /** Liga (ou desliga, sem id) uma build guardada a um personagem, que pode não ser o aberto. */
    seguir: (arquivo: string, id: string | null) => arquivo === build
      ? novo(() => enviar("/api/guia/seguir", { build: arquivo, id }))
      : mexer(() => enviar("/api/guia/seguir", { build: arquivo, id })),
    apagar: async (id: string) => {
      await mexer(async () => { const r = await fetch(`/api/guia/lista/${id}`, { method: "DELETE" }); if (!r.ok) throw new Error((await r.json()).detail); });
      if (g?.id === id) { setG(null); setMedida(null); setPasso(null); }
      if (nova?.id === id) setNova(null);
    },
    /** Vazio volta ao nome que veio com a build. */
    renomear: async (id: string, nome: string) => {
      setOcupado(true); setErro(null);
      try {
        const l = await enviar<Guardadas>(`/api/guia/lista/${id}/nome`, { nome });
        setGuardadas(l);
        const titulo = l.builds.find((b) => b.id === id)?.titulo;
        setG((x) => (x?.id === id && titulo ? { ...x, titulo } : x));
        return true;
      } catch (e) { setErro(e instanceof Error ? e.message : tr("Não deu para salvar o nome.")); return false; } finally { setOcupado(false); }
    },
    principal: (skill: string) => fazer(() => enviar("/api/guia/principal", { build, skill })),
    marcar,
    concluir: async (p: Passo, sim: boolean) => {
      if (sim && p.tipo === "no") { await marcar(p.nos); return; }
      if (!await fazer(() => enviar("/api/guia/feito", { build, passo: p.id, feito: sim }))) return;
      if (sim) setPasso(null);
      if (sim && p.tipo === "item" && p.nos) await marcar(p.nos);
    },
  };
}
export type GuiaDaVez = ReturnType<typeof useGuia>;

// --- textos de um passo ---------------------------------------------------------------
/** Frases inteiras por gênero do nome da peça (luvas e botas no plural, arma no feminino), para cada idioma traduzir a sua. */
const genero = (slot: string) => (slot === "Gloves" || slot === "Boots" ? 2 : slot.startsWith("Weapon") ? 1 : 0);
const PARECIDA = {
  curto: [tr("{0} parecido com o do guia"), tr("{0} parecida com a do guia"), tr("{0} parecidas com as do guia")],
  procure: [tr("Procure um {0} parecido"), tr("Procure uma {0} parecida"), tr("Procure umas {0} parecidas")],
  comprar: [tr("Se comprar um parecido, não abra mão de"), tr("Se comprar uma parecida, não abra mão de"), tr("Se comprar umas parecidas, não abra mão de")],
};
const parecida = (slot: string, frase: keyof typeof PARECIDA, ...valores: string[]) =>
  PARECIDA[frase][genero(slot)].replace(/\{(\d+)\}/g, (_m, i: string) => valores[Number(i)] ?? "");

/** `lista` é o nome curto para a lista de passos, quando o de sempre não cabe. */
function resumo(p: Passo): { curto: string; sub: string; titulo: string; lista?: string } {
  if (p.tipo === "no") {
    const onde = p.asc ? tr(" de ascendência") : p.set ? tr(" no set {0} de armas", ROMANO[p.set]) : "";
    return { curto: p.nome, sub: pontosTexto(p.pontos) + onde, titulo: tr("Ponha {0} em {1}", pontosTexto(p.pontos), p.nome) };
  }
  if (p.tipo === "skill") {
    const nomes = p.gemas.map((x) => x.pt);
    if (p.motivo === "principal") return { curto: nomes[0], sub: tr("gema nova, com {0} suportes", p.gemas[0].suportes.length), titulo: tr("Troque a skill principal por {0}", nomes[0]) };
    if (p.motivo === "suportes") return { curto: tr("Suportes de {0}", nomes[0]), sub: tr("faltam {0}", p.gemas[0].suportes.filter((s) => !s.tem).length), titulo: tr("Use os suportes do guia em {0}", nomes[0]) };
    return { curto: nomes.length === 1 ? nomes[0] : tr("{0} skills que faltam", nomes.length), sub: nomes.length === 1 ? tr("skill que falta") : nomes.join(", "), titulo: nomes.length === 1 ? tr("Pegue {0}", nomes[0]) : tr("Pegue as {0} skills que faltam", nomes.length) };
  }
  const peca = PECA[p.slot];
  const pede = p.nivel ? tr(", pede nível {0}", p.nivel) : "";
  if (p.nos) return { curto: tr("{0} com Sangue de Gigante", nomeDaPeca(p.item)), sub: tr("{0} e a peça{1}", pontosTexto(p.nos.length), pede), titulo: tr("Pegue Sangue de Gigante e o escudo") };
  if (p.arma_junto) return { curto: tr("{0} e {1}", nomeDaPeca(p.arma_junto), nomeDaPeca(p.item)), sub: tr("as duas peças juntas{0}", pede), titulo: tr("Troque a arma e a mão secundária juntas") };
  if (p.item.unico) return { curto: p.item.nome!, sub: tr("{0}, único{1}", peca, p.preco !== null ? `, ${emExalted(p.preco)}` : ""), titulo: tr("Compre {0}", p.item.nome) };
  return { curto: parecida(p.slot, "curto", peca), lista: peca, sub: `${p.item.base_pt ?? p.item.base}${pede}`, titulo: parecida(p.slot, "procure", peca.toLowerCase().replace(/ \d$/, "")) };
}
const ESPERA: Record<string, string> = { pontos: tr("faltam pontos"), nivel: tr("espera o nível"), atributos: tr("faltam atributos") };

function GanhoCurto({ dano, vida, liga }: { dano: number | null; vida: number | null; liga?: boolean }) {
  if (dano === null || vida === null) return <span className="ganho-curto sit-neutra">{tr("sem medida")}</span>;
  if (liga) return <span className="ganho-curto sit-ok">{tr("faz a skill funcionar")}</span>;
  if (!dano && !vida) return <span className="ganho-curto sit-neutra">{tr("não muda")}</span>;
  return (
    <span className="ganho-curto">
      {dano !== 0 && <span className={corDoGanho(dano)}>{pctComSinal(dano)} {tr("dano")}</span>}
      {vida !== 0 && <span className={corDoGanho(vida)}>{pctComSinal(vida)} {tr("vida")}</span>}
    </span>
  );
}

// --- trazer uma build --------------------------------------------------------------------
interface Baixado { arquivo: string; titulo: string; autor: string; etapas: number; quando: number }

function Trazer({ vez, primeira }: { vez: GuiaDaVez; primeira: boolean }) {
  const [achados, setAchados] = useState<Baixado[]>([]);
  const [codigo, setCodigo] = useState("");
  const [arrasta, setArrasta] = useState(false);
  const [lendo, setLendo] = useState(false);
  const trazer = async (pedido: Promise<boolean>) => { setLendo(true); if (await pedido) setCodigo(""); setLendo(false); };
  const jaTem = new Set(vez.guardadas?.builds.map((b) => b.original));
  const arquivo = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const ver = () => { if (!document.hidden) buscar<Baixado[]>("/api/guia/baixados").then(setAchados).catch(() => {}); };
    ver();
    const t = setInterval(ver, 3000);  // percebe sozinho o arquivo que acabou de ser baixado
    return () => clearInterval(t);
  }, []);
  const soltar = (e: React.DragEvent) => { e.preventDefault(); setArrasta(false); const f = e.dataTransfer.files[0]; if (f) trazer(vez.porArquivo(f)); };
  return (
    <div className={"coluna" + (arrasta ? " arrasta" : "")} onDragOver={(e) => { e.preventDefault(); setArrasta(true); }} onDragLeave={() => setArrasta(false)} onDrop={soltar}>
      <section className="bloco">
        {primeira ? <h1 className="titulo">{tr("Siga a build de quem você curte")}</h1> : <h1 className="titulo">{tr("Adicionar outra build")}</h1>}
        <p className="porque">{tr("Na página da build, copie o link ou o código, ou baixe o arquivo. O painel vê a classe, liga ao seu personagem e monta o passo a passo.")}</p>
        {lendo && <p className="cuidado" role="status">{tr("Lendo a build…")}</p>}
        {vez.erro && <p className="cuidado" role="alert">{vez.erro}</p>}
      </section>
      {achados.filter((a) => !jaTem.has(a.titulo)).map((a) => (
        <section className="bloco achado" key={a.arquivo + a.quando} aria-live="polite">
          <div>
            <h2>{a.titulo}</h2>
            <p className="sub">{a.autor && tr("De {0}. ", a.autor)}{a.etapas > 1 ? `${a.etapas} etapas. ` : ""}{tr("Está nos seus downloads.")}</p>
          </div>
          <button className="botao solido" disabled={vez.ocupado} onClick={() => trazer(vez.porBaixado(a.arquivo))}>{tr("Adicionar esta build")}</button>
        </section>
      ))}
      <section className="par bloco onde-achar">
        <div>
          <h3>{tr("No Mobalytics")}</h3>
          <p>{tr("Na página da build, clique neste botão. Se abrir uma janelinha, clique de novo nela. O painel acha o arquivo sozinho.")}</p>
          <span className="botao-do-site">{tr("Download Build File")}</span>
          <p className="regra">{tr("É o mais completo: costuma trazer a build por etapas, do ato 1 ao fim.")}</p>
          <div className="acoes">
            <LinkTrade className="botao" href={PAGINAS.mobalytics}>{tr("Abrir o Mobalytics ↗")}</LinkTrade>
            <button className="botao" disabled={vez.ocupado} onClick={() => arquivo.current?.click()}>{tr("Escolher o arquivo")}</button>
            <input ref={arquivo} type="file" accept=".zip,.build" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) trazer(vez.porArquivo(f)); e.target.value = ""; }} />
          </div>
        </div>
        <div>
          <h3>{tr("Com link ou código, sem baixar nada")}</h3>
          <p>{tr("Cole o link do pobb.in, do Maxroll (poe2/pob), do pob.codes ou do poe2db. No poe.ninja, copie o código do Path of Building e cole aqui.")}</p>
          <form className="cola" onSubmit={(e) => { e.preventDefault(); if (codigo.trim()) trazer(vez.porCodigo(codigo)); }}>
            <label htmlFor="codigo-da-build">{tr("Link ou código da build")}</label>
            <div className="campo-cola">
              <textarea id="codigo-da-build" value={codigo} spellCheck={false} placeholder={tr("Cole o link ou o código aqui")} onChange={(e) => setCodigo(e.target.value)}
                onPaste={(e) => { const t = e.clipboardData.getData("text"); if (!codigo.trim() && t.trim()) { e.preventDefault(); setCodigo(t); trazer(vez.porCodigo(t)); } }} />
              <button className="botao solido" disabled={vez.ocupado || !codigo.trim()}>{tr("Adicionar")}</button>
            </div>
          </form>
          <p className="regra">{tr("Traz os itens exatos e o nível das gemas. Se quem fez guardou a build por atos, as etapas vêm junto; se não, só a versão final.")}</p>
          <div className="acoes"><LinkTrade className="botao" href={PAGINAS.ninja}>{tr("Abrir o poe.ninja ↗")}</LinkTrade></div>
        </div>
      </section>
    </div>
  );
}

// --- as builds guardadas e quem segue cada uma ---------------------------------------------
function Renomear({ b, vez, fechar }: { b: { id: string; titulo: string; original: string }; vez: GuiaDaVez; fechar: () => void }) {
  const [nome, setNome] = useState(b.titulo);
  const salvar = async (n: string) => { if (await vez.renomear(b.id, n)) fechar(); };
  return (
    <form className="renomear" onSubmit={(e) => { e.preventDefault(); salvar(nome); }} onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); fechar(); } }}>
      <label htmlFor={`nome-${b.id}`}>{tr("Nome da build")}</label>
      <input id={`nome-${b.id}`} className="entrada" autoFocus maxLength={80} value={nome} onFocus={(e) => e.target.select()} onChange={(e) => setNome(e.target.value)} />
      <div className="acoes">
        <button className="botao solido" disabled={vez.ocupado || !nome.trim()}>{tr("Salvar")}</button>
        <button type="button" className="botao" onClick={fechar}>{tr("Cancelar")}</button>
        {b.titulo !== b.original && <button type="button" className="botao" disabled={vez.ocupado} onClick={() => salvar("")}>{tr("Voltar ao nome original")}</button>}
      </div>
    </form>
  );
}

function UmaGuardada({ b, vez, abrir }: { b: Guardada; vez: GuiaDaVez; abrir: (arquivo: string) => void }) {
  const [apaga, setApaga] = useState(false);
  const [renomeia, setRenomeia] = useState(false);
  const todos = vez.guardadas!.personagens;
  const servem = todos.filter((p) => b.seguem.includes(p.arquivo) || !b.classe || p.classe === b.classe);
  const recente = vez.nova?.id === b.id;
  const ligado = todos.find((p) => p.arquivo === vez.nova?.ligada);
  return (
    <li className={recente ? "recente" : undefined}>
      {renomeia ? <Renomear b={b} vez={vez} fechar={() => setRenomeia(false)} /> : <span className="quem">
        <b>{b.titulo}</b>
        <small>{[b.titulo !== b.original && b.original, b.autor && tr("De {0}", b.autor), classe(b.classe), b.etapas > 1 && `${b.etapas} etapas`].filter(Boolean).join(", ")}</small>
      </span>}
      {renomeia ? null : apaga ? (
        <div className="acoes" role="alert">
          <span>{tr("Apagar também o que você marcou como feito nela?")}</span>
          <button className="botao" disabled={vez.ocupado} onClick={() => vez.apagar(b.id)}>{tr("Apagar")}</button>
          <button className="botao" onClick={() => setApaga(false)}>{tr("Manter")}</button>
        </div>
      ) : (
        <div className="da-build">
          <button className="apagar" aria-label={tr("Renomear {0}", b.titulo)} onClick={() => setRenomeia(true)}>{tr("Renomear")}</button>
          <button className="apagar" aria-label={tr("Apagar {0}", b.titulo)} onClick={() => setApaga(true)}>{tr("Apagar")}</button>
        </div>
      )}
      {servem.length > 0 ? (
        <div className="seguidores" role="group" aria-label={tr("Quem segue {0}", b.titulo)}>
          {servem.map((p) => {
            const segue = b.seguem.includes(p.arquivo);
            return (
              <button key={p.arquivo} aria-pressed={segue} disabled={vez.ocupado} onClick={() => vez.seguir(p.arquivo, segue ? null : b.id)}>
                {segue ? "✓ " : ""}{p.nome}<small>{segue ? tr("segue esta") : tr("nível {0}", p.nivel)}</small>
              </button>
            );
          })}
        </div>
      ) : <p className="regra">{tr("Nenhum personagem seu é")} {classe(b.classe)}{tr(". Ela fica guardada até você ter um.")}</p>}
      {recente && servem.length > 0 && (
        <p className="chegou" role="status">
          {ligado ? <>{tr("Ligada a")} {ligado.nome} {tr("pela classe.")}</> : b.seguem.length === 0 ? tr("Mais de um personagem é desta classe. Escolha quem vai seguir.") : null}
        </p>
      )}
      {b.seguem.filter((a) => a !== vez.build).map((a) => {
        const p = todos.find((x) => x.arquivo === a);
        return p && <button key={a} className="botao" onClick={() => abrir(a)}>{tr("Abrir os passos de")} {p.nome}</button>;
      })}
    </li>
  );
}

function MinhasBuilds({ vez, abrir, voltar, adicionar }: { vez: GuiaDaVez; abrir: (arquivo: string) => void; voltar: (() => void) | null; adicionar: () => void }) {
  const l = vez.guardadas;
  if (!l) return <div className="esqueleto" style={{ height: 320 }} aria-busy="true" aria-label={tr("Procurando as builds guardadas")} />;
  if (l.builds.length === 0) return <Trazer vez={vez} primeira />;
  return (
    <div className="coluna">
      <section className="cabeca-do-guia">
        <div>
          <h1 className="titulo">{tr("Minhas builds")}</h1>
          <p className="sub">{tr("Toque no personagem para ele seguir a build. Cada um segue uma por vez, e o que você marcou como feito fica guardado se trocar.")}</p>
        </div>
        <div className="acoes"><button className="botao" onClick={adicionar}>{tr("Adicionar outra build")}</button>{voltar && <button className="botao solido" onClick={voltar}>{tr("Ver os passos")}</button>}</div>
      </section>
      <section className="bloco"><ul className="minhas-builds">{l.builds.map((b) => <UmaGuardada key={b.id} b={b} vez={vez} abrir={abrir} />)}</ul></section>
    </div>
  );
}

// --- um passo aberto -----------------------------------------------------------------------------
const ImagemDoItem = ({ i }: { i: Rotulos }) => (
  <Arte key={i.base + i.nome_en} src={`/api/icone/item?${new URLSearchParams({ base: i.base, nome: i.unico ? i.nome_en : "", raridade: i.unico ? "UNIQUE" : "RARE" })}`} alternativa={<span />} />
);

function Substitutos({ lista: l }: { lista: Alternativa[] }) {
  return (
    <ul className="substitutos">
      {l.map((a) => {
        const perde = queCaem(a.resistencias);
        return (
          <li key={a.nome_en}>
            <ImagemDoItem i={a} />
            <span className="quem"><b>{nomeDaPeca(a)}</b><small>{a.base_pt}{perde.length > 0 ? tr(". Você perde {0}", lista.format(perde)) : ""}</small></span>
            <span className="ganho-e-preco"><GanhoCurto dano={a.dano} vida={a.vida} /><small>{emExalted(a.preco)}</small></span>
            {a.trade && <LinkTrade className="botao" href={a.trade}>{tr("Trade ↗")}</LinkTrade>}
          </li>
        );
      })}
    </ul>
  );
}

function contras(p: PassoDeItem): string[] {
  const s: string[] = [], perde = queCaem(p.resistencias);
  if (perde.length) s.push(tr("Você perde {0}.", lista.format(perde)));
  if ((p.dano ?? 0) <= -2) s.push(tr("O seu dano cai {0}.", pctComSinal(p.dano!).slice(1)));
  if ((p.vida ?? 0) <= -2) s.push(tr("A sua vida efetiva cai {0}.", pctComSinal(p.vida!).slice(1)));
  const nivel = p.falta.find((f) => f.atributo === "Level"), atributos = p.falta.filter((f) => f.atributo !== "Level");
  if (nivel) s.push(tr("Pede nível {0}, e você está no {1}.", nivel.pede, nivel.tem));
  if (atributos.length) s.push(`${p.nos ? tr("A passiva triplica os atributos que a sua arma pede: ") : tr("Pede ")}${lista.format(atributos.map((f) => tr("{0} de {1} (você teria {2})", f.pede, NOME_DO_ATRIBUTO[f.atributo], f.tem)))}.`);
  return s;
}

/** O que é bom no passo, o que pesa contra e o que fazer enquanto ele não dá. */
function motivos(p: Passo, livres: number): { bom: React.ReactNode; contra: string[]; troca: React.ReactNode } {
  if (p.tipo === "no") {
    const falta = p.pontos - livres;
    return {
      bom: p.efeitos.length ? <ul className="mods">{p.efeitos.map((e, i) => <li key={i}><span>{e}</span></li>)}</ul> : <p>{tr("Sem descrição desta passiva.")}</p>,
      contra: p.set ? [tr("O guia põe estes pontos no set {0}: eles só valem com essa arma na mão. Por isso o painel não mostra o ganho.", ROMANO[p.set])] : [],
      troca: <p>{p.asc ? tr("Cada provação dá 2 pontos de ascendência. Se você ainda não tem o ponto, faça a próxima provação.")
        : falta > 0 && !p.set ? tr("Você tem {0}. Suba de nível ou devolva {1} {2} que o guia não usa, riscadas em vermelho na árvore.", livres === 1 ? tr("1 ponto livre") : tr("{0} pontos livres", Math.max(0, livres)), falta, falta === 1 ? tr("passiva") : tr("passivas"))
        : tr("Passiva não tem substituta igual. Em A minha, na tela Árvore, o painel mostra o que mais rende por ponto.")}</p>,
    };
  }
  if (p.tipo === "skill") return {
    bom: <ul className="mods">{p.gemas.map((g) => <li key={g.nome}><span><b>{g.pt}.</b> {p.motivo === "faltam" ? g.descricao ?? tr("Sem descrição.") : tr("Suportes do guia: {0}.", lista.format(g.suportes.map((s) => s.pt)) || "nenhum")}</span></li>)}</ul>,
    contra: [{
      principal: tr("Com a gema em nível baixo o dano pode cair. Suba ela antes de largar a skill que você usa hoje."),
      suportes: tr("A conta troca todos os seus suportes pelos do guia. Se você só tem alguns, o ganho é menor."),
      faltam: tr("O cálculo não conta bônus que dependem de usar a skill na hora certa. Por isso elas aparecem sem número."),
    }[p.motivo]],
    troca: <p>{p.motivo === "suportes" ? tr("Na tela Personagem, abra a skill para ver quais suportes mais rendem com o que você tem.") : tr("Siga com as skills que você já tem enquanto junta as gemas.")}</p>,
  };
  const chaves = p.item.unico ? [] : p.por_mod.slice(0, 2).map((m) => m.mod);
  return {
    bom: <>
      {p.nos && <p>{tr("Sangue de Gigante deixa a sua arma de duas mãos caber numa mão só, e o escudo entra na outra.")}</p>}
      {p.arma_junto && <p>{tr("A sua arma ocupa as duas mãos. A conta usa")} {nomeDaPeca(p.arma_junto)}{tr(", a arma do guia, junto com esta peça.")}</p>}
      {p.por_mod.length ? <ul className="mods">{p.por_mod.map((m, i) => <li key={i}><span>{m.mod}</span><GanhoCurto dano={m.dano} vida={m.vida} /></li>)}</ul> : <p>{tr("O ganho vem da peça inteira, não de um mod só.")}</p>}
    </>,
    contra: contras(p),
    troca: <>
      {chaves.length > 0 && <p>{parecida(p.slot, "comprar")} <b>{lista.format(chaves)}</b>.</p>}
      {p.nos && p.falta.length > 0 && <p>{tr("Enquanto faltarem atributos, siga com a arma de duas mãos sem escudo. Força e Destreza podem vir de anel, amuleto e das passivas de atributo.")}</p>}
      {p.alternativas.length > 0 ? <><h4>{tr("Dá para usar no lugar, hoje")}</h4><Substitutos lista={p.alternativas} /></>
        : !p.nos && !p.arma_junto && <p>{tr("Nenhum único do mesmo tipo, no seu nível e até 1 Divine, deixa a sua build melhor.")}</p>}
    </>,
  };
}

type Abas = { id: string; nome: string; selo?: [string, "ok" | "atencao" | ""]; corpo: React.ReactNode }[];
interface Aberto { rotulo: React.ReactNode; figura?: React.ReactNode; titulo: React.ReactNode; nums: [string, string, string?][]; acoes?: React.ReactNode; regra?: string; abas: Abas }

const emTexto = (v: number | null): [string, string] => [v === null ? tr("sem medida") : v ? pctComSinal(v) : tr("não muda"), v === null ? "sit-neutra" : corDoGanho(v)];

/** O que é preciso para desenhar passivas: a árvore do personagem e a arte do jogo. */
interface Desenho { arvore: ArvoreDados | null; arte: ArteCarregada | null; no: (id: number) => NoArvore | undefined }

/** Um passo de passiva ou de skill. As peças não entram aqui: ficam no equipamento do guia. */
function doPasso(p: PassoDeNo | PassoDeSkill, i: number, quantos: number, vez: GuiaDaVez, verArvore: () => void, des: Desenho): Aberto {
  const r = resumo(p), feito = vez.feitos.has(p.id), m = motivos(p, vez.d?.livres ?? 0);
  const [dano, corDano] = emTexto(p.dano), [vida, corVida] = emTexto(p.vida);
  const nums: Aberto["nums"] = [[dano, vez.g?.principal_pt ? tr("dano de {0}", vez.g.principal_pt) : tr("dano"), corDano], [vida, tr("vida efetiva"), corVida]];
  if (p.tipo === "no") nums.push([String(p.pontos), p.pontos === 1 ? tr("ponto") : tr("pontos, com o caminho")]);
  return {
    rotulo: <>{tr("Passo {0} de {1}", i + 1, quantos)} · {p.tipo === "no" ? (p.asc ? tr("Passiva de ascendência") : tr("Passiva da árvore")) : "Skills"}</>,
    figura: p.tipo === "skill" ? <span className="figura-gemas">{p.gemas.slice(0, 3).map((g) => <Encaixe key={g.nome} nome={g.pt} icone={g.icone} />)}</span> : <IconeDoNo arte={des.arte} no={des.no(p.alvo)} tamanho={56} />,
    titulo: feito ? tr("Feito: {0}", r.curto) : r.titulo, nums,
    acoes: <>
      {feito ? <button className="botao" disabled={vez.ocupado} onClick={() => vez.concluir(p, false)}>{tr("Ainda não fiz")}</button>
        : <button className="botao solido" disabled={vez.ocupado} onClick={() => vez.concluir(p, true)}>{p.tipo === "no" ? tr("Já pus no jogo") : tr("Já fiz")}</button>}
      {p.tipo === "no" && <button className="botao" onClick={verArvore}>{tr("Ver na árvore")}</button>}
    </>,
    abas: [
      { id: "porque", nome: tr("Por quê"), selo: m.contra.length ? [m.contra.length === 1 ? tr("1 contra") : tr("{0} contras", m.contra.length), "atencao"] : [tr("sem contras"), "ok"], corpo: (
        <div className={"sg-duas" + (p.tipo === "no" && des.arvore?.disponivel ? " com-mapa" : "")}>
          <div>
            <h3 className="secao-titulo">{tr("Por que é bom")}</h3>{m.bom}
            <h3 className="secao-titulo">{tr("O que pesa contra")}</h3>
            {m.contra.length ? <ul className="mods">{m.contra.map((c) => <li key={c}><span>{c}</span></li>)}</ul> : <p>{tr("Nada relevante")}.</p>}
          </div>
          {p.tipo === "no" && des.arvore?.disponivel ? (
            <div className="sg-mapa">
              <h3 className="secao-titulo">{tr("O caminho na árvore")}</h3>
              <button className="sg-mapa-botao" onClick={verArvore} title={tr("Ver na árvore")}><MiniArvore dados={des.arvore} arte={des.arte} caminho={p.nos} alvo={p.alvo} rotulo={tr("O caminho até {0}", p.nome)} /></button>
              <p className="atr-regra">{tr("Em laranja, os pontos que faltam. Clique para abrir na árvore.")}</p>
            </div>
          ) : p.tipo === "skill" ? (
            <div><h3 className="secao-titulo">{tr("As gemas")}</h3><ul className="sg-gemas">{p.gemas.map((g) => <li key={g.nome}><Encaixe nome={g.pt} icone={g.icone} grande /><span><b>{g.pt}</b><span className="encaixes">{g.suportes.map((x) => <span key={x.nome} className={x.tem ? undefined : "falta-encaixe"}><Encaixe nome={x.pt} icone={x.icone} suporte /></span>)}</span></span></li>)}</ul></div>
          ) : null}
        </div>
      ) },
      { id: "troca", nome: tr("Se ainda não dá"), corpo: <div className="sg-texto">{m.troca}</div> },
    ],
  };
}

// --- o equipamento do guia, montado no boneco ------------------------------------------------------
/** `vale`: verdadeiro se melhora a build hoje, falso se não, nulo quando não há conta (peça igual à sua, ou do set II). */
interface DoSet { p: PassoDeItem; vale: boolean | null }

/** A busca de uma peça rara do guia: como em Equipamento, o jogador marca os mods e o trade abre com todos eles obrigatórios. */
function useBuscaDaPeca(p: PassoDeItem, build: string, nivel: number) {
  const chave = `exigidos-guia|${build}|${p.id}`;
  const [marcados, setMarcados] = useState<Record<string, string>>(() => {
    try {
      const guardado = JSON.parse(localStorage.getItem(chave) ?? "null");
      if (guardado) return guardado;
    } catch { /* guardado ilegível: começa de novo */ }
    return Object.fromEntries(p.procurar.slice(0, 2).map((m) => [m.id, String(m.minimo)]));
  });
  // peça de uma etapa acima do seu nível: com o limite ligado, o trade viria vazio
  const [soEquipavel, setSoEquipavel] = useState(p.nivel <= nivel);
  const [url, setUrl] = useState<string | null>(null);
  const [orcamento] = useOrcamento();
  const escolhidos = p.procurar.filter((m) => m.id in marcados);
  const pedido = JSON.stringify({
    slot: p.slot, base: p.item.base, nivel: soEquipavel ? nivel : null, moeda: orcamento?.moeda ?? "qualquer", preco: orcamento?.preco || null,
    mods: escolhidos.map((m) => ({ id: m.id, minimo: Number(marcados[m.id].replace(",", ".")) || m.minimo })),
  });
  // frasco e patuá podem ir só com a base, que é o que diz o que eles fazem
  const n = escolhidos.length, pronta = n > 0 || doCinto(p.slot);
  useEffect(() => {
    setUrl(null);
    if (!pronta) return;
    let vivo = true;
    fetch("/api/guia/busca", { method: "POST", headers: { "Content-Type": "application/json" }, body: pedido })
      .then((r) => (r.ok ? r.json() : null)).then((r) => vivo && setUrl(r?.url ?? null)).catch(() => {});
    return () => { vivo = false; };
  }, [pedido, pronta]);
  const gravar = (novo: Record<string, string>) => { setMarcados(novo); localStorage.setItem(chave, JSON.stringify(novo)); };
  const alternar = (id: string, minimo: number) => {
    const { [id]: tinha, ...resto } = marcados;
    gravar(tinha === undefined ? { ...marcados, [id]: String(minimo) } : resto);
  };
  return { marcados, escolhidos, pronta, url, orcamento, nivel, soEquipavel, setSoEquipavel, alternar, mudar: (id: string, v: string) => gravar({ ...marcados, [id]: v }) };
}
const doCinto = (slot: string) => /^(Flask|Charm)/.test(slot);
type BuscaDaPeca = ReturnType<typeof useBuscaDaPeca>;

/** O mod com o mínimo pedido. Em "10 a 20 de dano" o trade filtra pela média, então o mínimo vai à parte. */
const comMinimo = (texto: string, minimo: string) =>
  (texto.match(/\d[\d.,]*/g)?.length === 1 ? texto.replace(/\d[\d.,]*/, minimo) : `${semAcentoNumero(texto)} (≥ ${minimo})`);

function BotaoDaBusca({ b }: { b: BuscaDaPeca }) {
  const n = b.escolhidos.length;
  return b.pronta && b.url
    ? <LinkTrade className="botao solido" href={b.url}>{n === 0 ? tr("Buscar esta base") : <>{tr("Buscar com")} {n === 1 ? tr("este mod") : tr("estes {0} mods", n)}</>} <span aria-hidden="true">↗</span></LinkTrade>
    : <button type="button" className="botao solido" disabled>{!b.pronta ? tr("Marque pelo menos um mod") : tr("Montando a busca…")}</button>;
}

function EscolherMods({ p, b, meus }: { p: PassoDeItem; b: BuscaDaPeca; meus: Set<string> }) {
  const fora = p.mods.filter((m) => !p.procurar.some((x) => x.texto === m));
  return (
    <fieldset className="montar-busca">
      <p className="regra">{tr("Os mods da peça do guia. Marque os que o item precisa ter: o trade abre só com eles, do mais barato ao mais caro.")}</p>
      <div><div className="orcamento-linha"><span className="rotulo">{tr("Pagar até")}</span><CamposDePreco /></div>
        <p className="regra">{frasePreco(b.orcamento)}</p></div>
      <ul>
        {p.procurar.map((m) => {
          const ligado = m.id in b.marcados;
          return (
            <li key={m.id} className={ligado ? "ligado" : undefined}>
              <label>
                <input type="checkbox" checked={ligado} onChange={() => b.alternar(m.id, m.minimo)} />
                <span>{m.texto}{(m.dano + m.vida >= 1 || meus.has(semAcentoNumero(m.texto))) && <small>
                  {m.dano + m.vida >= 1 && <GanhoCurto dano={m.dano} vida={m.vida} />}
                  {meus.has(semAcentoNumero(m.texto)) && <span className="sit-ok"> {tr("a sua tem")}</span>}
                </small>}</span>
              </label>
              {ligado && (
                <label className="minimo" title={tr("Valor mínimo na busca")}><span className="mono" aria-hidden="true">≥</span>
                  <input inputMode="decimal" value={b.marcados[m.id]} aria-label={tr("Valor mínimo de {0}", semAcentoNumero(m.texto))} onChange={(e) => b.mudar(m.id, e.target.value)} />
                </label>
              )}
            </li>
          );
        })}
      </ul>
      <label className="so-equipavel">
        <input type="checkbox" checked={b.soEquipavel} onChange={(e) => b.setSoEquipavel(e.target.checked)} />
        <span>{tr("Só o que o meu nível equipa")}<small>{tr("até o nível {0}", b.nivel)}</small></span>
      </label>
      {fora.length > 0 && <p className="regra">{tr("Fora da busca, mas na peça do guia: {0}.", lista.format(fora))}</p>}
      <p className="regra">{tr("Poucos resultados? Baixe os mínimos ou desmarque um mod.")}</p>
    </fieldset>
  );
}

function FichaDoGuia({ x, set, vez, painel, versao, verArvore }: { x: DoSet; set: number; vez: GuiaDaVez; painel: Painel; versao: string; verArvore: (p: Passo) => void }) {
  const [aba, setAba] = useState("porque");
  const { p, vale } = x, feito = vez.feitos.has(p.id), c = contras(p);
  const minha: Item | null = set === 1 ? painel.slots.find((s) => s.slot === p.slot)?.item ?? null : null;
  const meus = new Set(minha ? [...minha.implicitos, ...minha.mods].map(semAcentoNumero) : []);
  const b = useBuscaDaPeca(p, painel.build!.arquivo, painel.build!.nivel), filtra = p.procurar.length > 0;
  const ganhoDe = (mod: string) => p.por_mod.find((m) => m.mod === mod);
  const abas: [string, string][] = [["porque", tr("Por que está na build")], ["procurar", tr("O que procurar")],
    ...(set === 1 ? [["comparar", tr("A sua e a do guia")] as [string, string]] : []),
    ...(vale !== null ? [["lugar", p.alternativas.length ? tr("No lugar ({0})", p.alternativas.length) : tr("No lugar")] as [string, string]] : [])];
  const escolhida = abas.some(([id]) => id === aba) ? aba : "porque";
  return (
    <div className={"sg-ficha " + (p.item.unico ? "unico" : "raro")}>
      <h2><span className="nome-do-item">{nomeDaPeca(p.item)}</span></h2>
      <p className="rotulo">{tr("{0} do guia", PECA[p.slot])} · {p.item.unico ? tr("único") : tr("rara, base {0}", p.item.base_pt)}{p.nivel ? ` · ${tr("pede nível {0}", p.nivel)}` : ""}</p>
      {vale !== null && (
        <div className="atr-nums">
          {([[p.dano, vez.g?.principal_pt ? tr("dano de {0}", vez.g.principal_pt) : tr("dano")], [p.vida, tr("vida efetiva")]] as const).map(([v, r]) => <div key={r}><strong className={emTexto(v)[1]}>{emTexto(v)[0]}</strong><span>{r}</span></div>)}
          {p.preco !== null && <div><strong>{emExalted(p.preco)}</strong><span>{tr("referência do poe.ninja")}</span></div>}
        </div>
      )}
      <p className="sg-estado">
        {feito ? <span className="sit-ok">{tr("✓ Você marcou que já tem.")}</span>
          : vale ? <><span className="sit-ok">{tr("✓ Vale copiar hoje.")}</span>{p.espera && ESPERA[p.espera] ? <> <span className="sit-atencao">▲ {primeira(ESPERA[p.espera])}.</span></> : null}</>
          : vale === false ? <><span className="sit-neutra">{tr("● Hoje não vale copiar:")}</span> {c.length ? c.join(" ") : tr("Dá quase o mesmo que {0} que você usa.", comArtigo(p.slot))}</>
          : p.igual ? <span className="sit-ok">{tr("✓ Você já usa esta peça.")}</span>
          : set === 2 ? tr("Peça do set II de armas. O painel mede com o set I na mão, então aqui não há ganho calculado.")
          : tr("Sem conta: não deu para comparar esta peça com o que você usa hoje.")}
      </p>
      <div className="acoes">
        {filtra ? <BotaoDaBusca b={b} /> : p.trade && <LinkTrade className="botao solido" href={p.trade}>{tr("Ver no trade ↗")}</LinkTrade>}
        {vale && (feito ? <button className="botao" disabled={vez.ocupado} onClick={() => vez.concluir(p, false)}>{tr("Ainda não tenho")}</button>
          : <button className="botao" disabled={vez.ocupado} onClick={() => vez.concluir(p, true)}>{tr("Já tenho")}</button>)}
        {p.nos && <button className="botao" onClick={() => verArvore(p)}>{tr("Ver na árvore")}</button>}
      </div>
      {filtra && b.escolhidos.length > 0 && <p className="atr-regra">{tr("O item precisa ter {0}. Mude em O que procurar.", lista.format(b.escolhidos.map((m) => comMinimo(m.texto, b.marcados[m.id]))))}</p>}
      <div className="atr-abas" role="tablist">
        {abas.map(([id, nome]) => <button key={id} role="tab" aria-selected={id === escolhida} onClick={() => setAba(id)}>{nome}</button>)}
      </div>
      {escolhida === "porque" && <>
        {p.nos && <p>{tr("Sangue de Gigante deixa a sua arma de duas mãos caber numa mão só, e o escudo entra na outra.")}</p>}
        {p.arma_junto && <p>{tr("A sua arma ocupa as duas mãos. A conta usa")} {nomeDaPeca(p.arma_junto)}{tr(", a arma do guia, junto com esta peça.")}</p>}
        {p.por_mod.length > 0 ? <p>{tr("No guia ela entra por")} <b>{lista.format(p.por_mod.map((m) => m.mod))}</b>.</p>
          : vale !== null && <p>{tr("O ganho vem da peça inteira, não de um mod só.")}</p>}
        <h3 className="secao-titulo">{tr("O que cada mod faz por você")}</h3>
        <ul className="mods">{p.mods.map((m, i) => { const g = ganhoDe(m); return <li key={i}><span>{m}</span>{g ? <GanhoCurto dano={g.dano} vida={g.vida} /> : null}</li>; })}</ul>
        {vale !== null && <p className="atr-regra">{tr("O número ao lado é quanto aquele mod sozinho melhora a sua build de hoje. Mod sem número não muda o dano nem a vida efetiva na conta do PoB2; pode servir para outra coisa, como velocidade ou atributo.")}</p>}
      </>}
      {escolhida === "procurar" && <>
        {filtra ? <EscolherMods p={p} b={b} meus={meus} /> : <>
          <p>{p.item.unico ? tr("É um item único: procure pelo nome.") : tr("Procure a mesma base com os mods abaixo.")}</p>
          <ul className="mods">{p.mods.map((m, i) => <li key={i}><span>{m}</span>{meus.has(semAcentoNumero(m)) && <span className="sit-ok">{tr("a sua tem")}</span>}</li>)}</ul>
        </>}
        {c.length > 0 && <><h3 className="secao-titulo">{tr("O que pesa contra")}</h3><ul className="mods">{c.map((y) => <li key={y}><span>{y}</span></li>)}</ul></>}
        {p.nos && p.falta.length > 0 && <p>{tr("Enquanto faltarem atributos, siga com a arma de duas mãos sem escudo. Força e Destreza podem vir de anel, amuleto e das passivas de atributo.")}</p>}
      </>}
      {escolhida === "comparar" && <>
        <div className="sg-duas">
          <div>
            <h3 className="secao-titulo">{tr("A sua")}</h3>
            {minha ? <><div className="peca-curta"><ArteDaPeca build={painel.build!.arquivo} versao={versao} slot={p.slot} /><p>{nomeDoItem(minha)}<small className="rotulo"> {minha.base_pt ?? minha.base}</small></p></div>
              <ul className="mods">{[...minha.implicitos, ...minha.mods].map((m, k) => <li key={k}><span>{m}</span></li>)}</ul></> : <p className="vazio">{tr("Você não usa nada neste lugar.")}</p>}
          </div>
          <div>
            <h3 className="secao-titulo">{tr("A do guia")}</h3>
            <div className="peca-curta"><ImagemDoItem i={p.item} /><p>{nomeDaPeca(p.item)}{p.item.unico && <small className="rotulo"> {p.item.base_pt}</small>}</p></div>
            <ul className="mods">{p.mods.map((m, k) => <li key={k}><span>{m}</span>{meus.has(semAcentoNumero(m)) && <span className="sit-ok">{tr("a sua tem")}</span>}</li>)}</ul>
          </div>
        </div>
        <p className="atr-regra">{tr("As contas usam a sua build salva: depois de equipar, atualize o personagem para os números acompanharem.")}</p>
      </>}
      {escolhida === "lugar" && (p.alternativas.length > 0 ? <><h3 className="secao-titulo">{tr("Dá para usar no lugar, hoje")}</h3><Substitutos lista={p.alternativas} /></>
        : <p className="atr-vazio">{p.nos || p.arma_junto ? tr("Esta peça entra junto com outra mudança, então o painel não procura substituto para ela.") : tr("Nenhum único do mesmo tipo, no seu nível e até 1 Divine, deixa a sua build melhor.")}</p>)}
    </div>
  );
}

/** Frasco ou patuá do guia: o que ele faz e a busca no trade, sem conta de ganho. */
function FichaDoCinto({ p, build }: { p: PecaDoCinto; build: { arquivo: string; nivel: number } }) {
  const b = useBuscaDaPeca(p, build.arquivo, build.nivel), patua = p.slot.startsWith("Charm");
  return (
    <div className={"sg-ficha " + qualidadeDoCinto(p)}>
      <h2><span className="nome-do-item">{nomeDaPeca(p.item)}</span></h2>
      <p className="rotulo">{tr("{0} do guia", PECA[p.slot])} · {p.item.unico ? tr("único, base {0}", p.item.base_pt) : p.mods.length ? tr("mágico") : tr("sem mods no guia")}{p.nivel ? ` · ${tr("pede nível {0}", p.nivel)}` : ""}</p>
      {p.igual && <p className="sg-estado"><span className="sit-ok">{p.item.unico ? tr("✓ Você já usa este.") : tr("✓ Você já usa um desta base.")}</span></p>}
      <div className="acoes">
        {!p.item.unico ? <BotaoDaBusca b={b} /> : p.trade && <LinkTrade className="botao solido" href={p.trade}>{tr("Ver no trade ↗")}</LinkTrade>}
        {p.preco !== null && <span className="rotulo">{emExalted(p.preco)} · {tr("referência do poe.ninja")}</span>}
      </div>
      {b.escolhidos.length > 0 && <p className="atr-regra">{tr("O item precisa ter {0}.", lista.format(b.escolhidos.map((m) => comMinimo(m.texto, b.marcados[m.id]))))}</p>}
      {p.efeito.length > 0 && <><h3 className="secao-titulo">{tr("O que ele faz")}</h3><ul className="mods">{p.efeito.map((m) => <li key={m}><span>{m}</span></li>)}</ul></>}
      {p.procurar.length > 0 ? <><h3 className="secao-titulo">{tr("O que procurar")}</h3><EscolherMods p={p} b={b} meus={new Set()} /></>
        : p.mods.length > 0 ? <><h3 className="secao-titulo">{tr("Mods")}</h3><ul className="mods">{p.mods.map((m) => <li key={m}><span>{m}</span></li>)}</ul></>
        : <p>{patua ? tr("O guia pede só esta base: qualquer patuá dela serve.") : tr("O guia pede só esta base: qualquer frasco dela serve.")}</p>}
    </div>
  );
}
const qualidadeDoCinto = (p: PecaDoCinto) => (p.item.unico ? "unico" : p.mods.length ? "magico" : "normal");

function EquipamentoDoGuia({ vez, d, etapa, painel, versao, verArvore }: { vez: GuiaDaVez; d: Medida; etapa: string; painel: Painel; versao: string; verArvore: (p: Passo) => void }) {
  const [clicada, setClicada] = useState<string | null>(null);
  const [set, setSet] = useState(1);
  const ficha = useRef<HTMLDivElement>(null);
  const doSet1: Record<string, DoSet> = {}, doSet2: Record<string, DoSet> = {};
  for (const p of vez.passos) if (p.tipo === "item") doSet1[p.slot] = { p, vale: true };
  for (const p of d.nao_copiar) doSet1[p.slot] ??= { p, vale: false };
  for (const p of d.outras ?? []) doSet1[p.slot] ??= { p, vale: null };
  for (const p of d.set2 ?? []) doSet2[p.slot] = { p, vale: null };
  const temSet2 = Object.keys(doSet2).length > 0, qualSet = temSet2 ? set : 1;
  const noLugar = (slot: string): DoSet | null => (qualSet === 2 && slot.startsWith("Weapon") ? doSet2[slot] : doSet1[slot]) ?? null;
  const cinto = d.cinto ?? [], naCinta = cinto.find((p) => p.slot === clicada) ?? null;
  const cheios = LUGARES.map((l) => l.slot).filter((s) => noLugar(s));
  const aberta = clicada && noLugar(clicada) ? clicada : cheios.find((s) => noLugar(s)!.vale && !vez.feitos.has(noLugar(s)!.p.id)) ?? cheios[0] ?? null;
  const x = aberta && !naCinta ? noLugar(aberta) : null;
  const todas = Object.values(doSet1), valem = todas.filter((y) => y.vale).length, medidas = todas.filter((y) => y.vale !== null).length;
  const abrir = (slot: string) => {
    setClicada(slot);
    // em tela estreita a ficha fica embaixo do boneco: leva até ela
    requestAnimationFrame(() => { const r = ficha.current?.getBoundingClientRect(); if (r && r.top > innerHeight * 0.7) ficha.current!.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); });
  };
  return (
    <section className="atr-detalhe sg-solta" aria-live="polite">
      <div className="atr-solucoes sg-rola">
        <div className="atr-veredito">
          <span className="rotulo">{tr("Equipamento do guia")} · {etapa}</span>
          <h2>{todas.length === 0 ? tr("O guia não traz peças nesta etapa.")
            : d.passou ? tr("O set do guia nesta etapa. Você já passou dela, então o painel não mede peça por peça.")
            : valem ? <>{tr("O set do guia nesta etapa:")} <em className="sit-ok">{valem === 1 ? tr("1 peça vale copiar") : tr("{0} peças valem copiar", valem)}</em> {tr("hoje, de {0} medidas.", medidas)}</>
            : tr("O set do guia nesta etapa: nenhuma das {0} peças vale copiar hoje.", medidas)}</h2>
          <p className="atr-regra">{tr("Clique numa peça para ver por que ela está na build e o que procurar. As apagadas são as que hoje não melhoram a sua build.")}</p>
        </div>
        {todas.length > 0 && (
          <div className="sg-equip">
            <div className="sg-boneco">
              {temSet2 && (
                <div className="sg-sets">
                  <span className="rotulo">{tr("Set de armas")}</span>
                  <div className="segmentos" role="group" aria-label={tr("Set de armas")}>
                    {[1, 2].map((n) => <button key={n} aria-pressed={qualSet === n} aria-label={tr("Set {0}", ROMANO[n])} onClick={() => { setSet(n); setClicada(n === 2 ? Object.keys(doSet2)[0] : null); }}>{ROMANO[n]}</button>)}
                  </div>
                </div>
              )}
              <div className="boneco">
                {LUGARES.map((l) => {
                  const y = noLugar(l.slot), marcada = y && vez.feitos.has(y.p.id);
                  return (
                    <button key={l.slot} className={"vaga " + (y ? (y.p.item.unico ? "unico" : "raro") : "") + (y && y.vale === false ? " quieta" : "")} style={{ gridArea: l.area }} disabled={!y}
                      aria-pressed={!!x && l.slot === aberta} aria-label={`${PECA[l.slot]}: ${y ? nomeDaPeca(y.p.item) : tr("vazio")}`} onClick={() => abrir(l.slot)}>
                      {y ? <ImagemDoItem i={y.p.item} /> : l.curto}
                      {y && (marcada ? <em className="feita">{tr("tenho")}</em> : y.vale ? <em>{tr("copiar")}</em> : null)}
                    </button>
                  );
                })}
              </div>
              {cinto.length > 0 && (
                <div className="sg-cinto">
                  {([["Flask", tr("Frascos")], ["Charm", tr("Patuás")]] as const).map(([tipo, nome]) => {
                    const dele = cinto.filter((p) => p.slot.startsWith(tipo));
                    return dele.length > 0 && (
                      <div key={tipo} role="group" aria-label={nome}>
                        <span className="rotulo">{nome}</span>
                        <div>{dele.map((p) => (
                          <button key={p.slot} className={"vaga " + qualidadeDoCinto(p)} aria-pressed={p === naCinta} title={nomeDaPeca(p.item)}
                            aria-label={`${PECA[p.slot]}: ${nomeDaPeca(p.item)}`} onClick={() => abrir(p.slot)}><ImagemDoItem i={p.item} /></button>
                        ))}</div>
                      </div>
                    );
                  })}
                </div>
              )}
              {d.cinto === null && <p className="atr-regra">{tr("Esta build foi adicionada antes de o painel ler frascos e patuás. Adicione o arquivo ou o link dela de novo para vê-los aqui.")}</p>}
              <p className="atr-regra">{tr("Cada ganho é medido sozinho no seu personagem de hoje, então eles não se somam. O guia não traz explicações: os motivos e os substitutos saem dessa conta. Frascos e patuás aparecem sem ganho, e as joias ficam de fora.")}</p>
            </div>
            <div ref={ficha}>{naCinta ? <FichaDoCinto key={naCinta.id} p={naCinta} build={painel.build!} /> : x && <FichaDoGuia key={x.p.id} x={x} set={qualSet} vez={vez} painel={painel} versao={versao} verArvore={verArvore} />}</div>
          </div>
        )}
      </div>
    </section>
  );
}

function dasSkills(vez: GuiaDaVez, d: Medida, t: Contagem, etapa: string): Aberto {
  const falta = d.skills.filter((s) => !s.tem), tem = d.skills.filter((s) => s.tem);
  return {
    rotulo: <>{tr("Skills e suportes")} · {etapa}</>,
    titulo: <>{tr("Você tem")} <em className={t.skills[0] >= t.skills[1] ? "sit-ok" : "sit-atencao"}>{tr("{0} das {1} skills", t.skills[0], t.skills[1])}</em> {tr("e {0} dos {1} suportes desta etapa.", t.suportes[0], t.suportes[1])}</>,
    nums: [[tr("{0} de {1}", t.skills[0], t.skills[1]), "skills"], [tr("{0} de {1}", t.suportes[0], t.suportes[1]), tr("suportes")]],
    abas: [
      { id: "faltam", nome: tr("Faltam"), selo: [String(falta.length), falta.length ? "atencao" : "ok"], corpo: falta.length ? (
        <><p className="atr-conclusao">{tr("Skills do guia que você ainda não tem. Toque numa para ler o que ela faz e os suportes.")}</p><SkillsDoGuia vez={vez} skills={falta} /></>
      ) : <p className="atr-vazio">{tr("Você tem todas as skills desta etapa.")}</p> },
      { id: "tem", nome: tr("Você tem"), selo: [String(tem.length), tem.length ? "ok" : ""], corpo: tem.length ? (
        <><p className="atr-conclusao">{tr("Os encaixes apagados são suportes do guia que você ainda não pôs. Toque numa skill para ver os suportes e quais deixam ela mais forte.")}</p><SkillsDoGuia vez={vez} skills={tem} /></>
      ) : <p className="atr-vazio">{tr("Nenhuma skill desta etapa está na sua build.")}</p> },
    ],
  };
}

// --- a tela ---------------------------------------------------------------------------------------
type Visao = "passos" | "pecas" | "skills" | "evo" | "notas";

export function TelaSeguir({ vez, abrir, painel, versao, verArvore, evolucao, arvore }: {
  vez: GuiaDaVez; abrir: (arquivo: string) => void; painel: Painel; versao: string; verArvore: (comPasso: boolean) => void; arvore: ArvoreDados | null;
  /** A evolução por ato: solta embaixo das outras telas, ou em abas dentro do detalhe, contra a etapa aberta. */
  evolucao: ((etapa: number | null) => React.ReactNode) | null;
}) {
  const [renomeia, setRenomeia] = useState(false);
  const [naLista, setNaLista] = useState(false);  // abriu Minhas builds com uma build já seguida
  const [adiciona, setAdiciona] = useState(false);  // abriu "Adicionar outra build"
  const [visao, setVisao] = useState<Visao>("passos");
  const [aba, setAba] = useState<string | null>(null);
  const mais = useRef<HTMLDetailsElement>(null);
  const { g, d } = vez;
  const arte = useArte(arvore?.disponivel ? vez.build : undefined);
  const nos = useMemo(() => new Map((arvore?.disponivel ? arvore.nos : []).map((n) => [n.id, n])), [arvore]);
  const des: Desenho = { arvore, arte, no: (id) => nos.get(id) };
  useEffect(() => { if (vez.nova) setAdiciona(false); }, [vez.nova]);  // chegou: mostra onde ela ficou
  const adicionar = () => { vez.esquecerNova(); setAdiciona(true); document.querySelector(".conteudo")?.scrollTo(0, 0); };
  if (g === undefined) return <div className="esqueleto" style={{ height: 320 }} aria-busy="true" aria-label={tr("Procurando a build que você segue")} />;
  // Build nova ligada ao personagem aberto: os passos dela já aparecem. Nos outros casos a lista diz o que aconteceu.
  const chegou = vez.nova && vez.nova.id !== g?.id;
  if (adiciona && !vez.nova) return (
    <>
      <div className="coluna">
        <div className="acoes" style={{ margin: 0 }}><button className="botao" onClick={() => setAdiciona(false)}>{tr("Voltar sem adicionar")}</button></div>
        <Trazer vez={vez} primeira={false} />
      </div>
      {evolucao?.(null)}
    </>
  );
  if (g === null || naLista || chegou) return <><MinhasBuilds vez={vez} abrir={abrir} adicionar={adicionar} voltar={g && (() => { setNaLista(false); vez.esquecerNova(); })} />{evolucao?.(null)}</>;

  const e = g.etapas[vez.etapa], t = e.tem;
  // os passos são de passiva e de skill; as peças ficam no equipamento do guia
  const passos = vez.passos.filter((p): p is PassoDeNo | PassoDeSkill => p.tipo !== "item"), pecas = vez.passos.filter((p) => p.tipo === "item").length;
  const pela = passos.filter((p) => !vez.feitos.has(p.id)).length;
  const daVez = passos.find((p) => p.id === vez.passo?.id) ?? passos.find((p) => !vez.feitos.has(p.id)) ?? passos[0] ?? null;
  const fechar = () => mais.current?.removeAttribute("open");
  const visoes: [Visao, string, string][] = [
    ["passos", tr("Passos"), !d ? tr("medindo…") : d.passou ? tr("etapa já passada") : pela === 0 ? tr("tudo feito") : pela === 1 ? tr("1 pela frente") : tr("{0} pela frente", pela)],
    ["pecas", tr("Equipamento do guia"), !d ? tr("medindo…") : d.passou ? tr("o set montado") : tr("o set montado, {0} valem copiar", pecas)],
    ["skills", tr("Skills e suportes"), tr("{0} de {1} skills, {2} de {3} suportes", t.skills[0], t.skills[1], t.suportes[0], t.suportes[1])],
    ...(evolucao ? [["evo", tr("Evolução"), tr("quanto falta para o guia")] as [Visao, string, string]] : []),
    ...(g.notas ? [["notas", tr("Notas de quem fez a build"), g.autor ? tr("De {0}", g.autor) : ""] as [Visao, string, string]] : []),
  ];
  const qual: Visao = visoes.some(([id]) => id === visao) ? visao : "passos";
  const i = daVez ? passos.indexOf(daVez) : -1;
  const aberto: Aberto | null = !d ? null : qual === "skills" ? dasSkills(vez, d, t, e.nome)
    : qual === "passos" && daVez ? doPasso(daVez, i, passos.length, vez, () => { vez.setPasso(daVez.id); verArvore(true); }, des) : null;
  const escolhida = aberto ? aberto.abas.find((a) => a.id === aba) ?? aberto.abas[0] : null;

  return (
    <section className={"atributos seguir" + (qual === "pecas" ? " livre" : "")}>
      <header className="sg-topo">
        <div>
          {renomeia ? <Renomear b={g} vez={vez} fechar={() => setRenomeia(false)} /> : <h1 className="titulo">{g.titulo}</h1>}
          <p className="sub">
            {[g.autor && tr("Build de {0}", g.autor), classe(g.classe), e.nivel && tr("nível {0}", e.nivel)].filter(Boolean).join(", ")}
            {g.link && /^https:\/\/(mobalytics\.gg|pobb\.in|maxroll\.gg|pob\.codes|poe2db\.tw)\//.test(g.link) && <> <LinkTrade href={g.link}>{tr("Abrir o guia ↗")}</LinkTrade></>}
          </p>
        </div>
        <div className="acoes">
          {g.skills.length > 1 && (
            <label className="campo skill-do-guia"><span className="rotulo">{tr("Medir o dano de")}</span>
              <select value={g.principal ?? ""} disabled={vez.ocupado} onChange={(ev) => vez.principal(ev.target.value)}>
                {!g.principal && <option value="">{tr("escolha a skill")}</option>}
                {g.skills.map((s) => <option key={s.nome} value={s.nome}>{s.pt}</option>)}
              </select>
            </label>
          )}
          <button className="botao solido" onClick={() => verArvore(false)}>{tr("Ver na árvore")}</button>
          <button className="botao" onClick={() => { vez.esquecerNova(); setNaLista(true); }}>{tr("Minhas builds")}{vez.guardadas && vez.guardadas.builds.length > 1 ? ` (${vez.guardadas.builds.length})` : ""}</button>
          <details className="sg-mais" ref={mais}>
            <summary className="botao" aria-label={tr("Mais ações")}>⋯</summary>
            <div>
              <button onClick={() => { fechar(); setRenomeia(true); }}>{tr("Renomear")}</button>
              <button onClick={() => { fechar(); adicionar(); }}>{tr("Adicionar outra build")}</button>
            </div>
          </details>
        </div>
      </header>

      <div className="sg-faixa">
        {g.outra_classe && <p className="aviso"><b>{tr("Outra classe.")}</b> {tr("Esta build é de")} {classe(g.classe)}{tr(". As passivas e muitas peças não servem para o seu personagem.")}</p>}
        {g.outra_ascendencia && <div className="aviso"><b>{tr("Ascendência do guia:")} {g.outra_ascendencia.nome}.</b> {g.outra_ascendencia.minha ? tr("O seu personagem é {0}, então os pontos dela não entram na conta.", g.outra_ascendencia.minha) : tr("Escolha essa ao terminar a primeira provação.")}
          {g.outra_ascendencia.etapas[vez.etapa].length > 0 && <details className="sg-asc"><summary>{tr("Ver os pontos dela nesta etapa")}</summary><ul>{g.outra_ascendencia.etapas[vez.etapa].map((n) => <li key={n.nome}><b>{n.nome}:</b> {n.efeitos.join(". ")}</li>)}</ul></details>}</div>}
        {g.fora > 0 && <p className="aviso"><b>{tr("Ficou coisa de fora.")}</b> {g.fora === 1 ? tr("Um item ou passiva do guia não foi reconhecido") : tr("{0} itens ou passivas do guia não foram reconhecidos", g.fora)} {tr("nesta versão do jogo.")}</p>}
        {vez.erro && <p className="aviso" role="alert"><b>{tr("Não deu:")}</b> {vez.erro}</p>}
        {d?.sem_dano && !d.passou && <p className="aviso"><b>{tr("Sem dano para comparar.")}</b> {g.principal_pt} {tr("não funciona com a arma que você usa hoje. Troque a arma primeiro ou escolha outra skill em “Medir o dano de”.")}</p>}
        {g.etapas.length > 1 ? (
          <div className="sg-etapas" role="group" aria-label={tr("Etapas da build")}>
            {g.etapas.map((x, k) => (
              <button key={k} aria-pressed={k === vez.etapa} onClick={() => { vez.setEtapa(k); setAba(null); }}>
                <b>{k < g.proxima && <span className="sit-ok" aria-hidden="true">✓ </span>}{x.nome}</b><small>{k === g.proxima ? tr("sua próxima, ") : ""}{x.tem.pct}{tr("% das passivas")}</small>
                <i aria-hidden="true"><u style={{ width: `${x.tem.pct}%` }} /></i>
              </button>
            ))}
          </div>
        ) : <p className="regra">{tr("Esta build veio sem etapas: só a versão final. O painel põe os passos na ordem do que mais rende para você hoje.")}</p>}
        <div className="sg-visoes" role="tablist" aria-label={tr("O que ver desta etapa")}>
          {visoes.map(([id, nome, sub]) => <button key={id} role="tab" aria-selected={id === qual} onClick={() => { setVisao(id); setAba(null); }}><b>{nome}</b><small>{sub}</small></button>)}
        </div>
      </div>

      <div className={"atr-corpo sg-corpo" + (qual === "passos" ? "" : " larga")}>
        {qual === "passos" && (
          <div className="sg-lado">
            <div className="sg-lista" aria-busy={vez.medindo}>
              {vez.erroDaMedida ? <p className="atr-vazio" role="alert">{vez.erroDaMedida}</p>
                : !d ? <><h3><span>{tr("Medindo no seu personagem…")}</span></h3><p className="regra">{tr("Na primeira vez leva alguns segundos por etapa.")}</p><div className="esqueleto" style={{ height: 200 }} /></>
                : d.passou ? <><h3><span>{tr("Você já passou desta etapa")}</span></h3><p className="regra">{tr("Você tem")} {t.passivas[0]} {tr("das")} {t.passivas[1]} {tr("passivas dela, e os itens são de nível baixo.")}</p>
                  {vez.etapa !== g.proxima && <button className="botao solido" onClick={() => vez.setEtapa(g.proxima)}>{tr("Ir para")} {g.etapas[g.proxima].nome}</button>}</>
                : <>
                  <h3><span>{tr("Passivas e skills")}</span><span role="status">{vez.medindo ? tr("refazendo as contas…") : ""}</span></h3>
                  {passos.length === 0 && <p className="regra">{tr("Nenhuma passiva ou skill desta etapa muda a sua build agora. Veja o equipamento do guia.")}</p>}
                  {passos.map((p, k) => {
                    const r = resumo(p), ok = vez.feitos.has(p.id);
                    return (
                      <button key={p.id} className={"sg-item com-figura" + (ok ? " feito" : "")} aria-pressed={daVez?.id === p.id} title={r.curto} onClick={() => { vez.setPasso(p.id); setAba(null); }}>
                        <span className="fig">{p.tipo === "no" ? <IconeDoNo arte={arte} no={nos.get(p.alvo)} tamanho={38} /> : <Encaixe nome={p.gemas[0].pt} icone={p.gemas[0].icone} />}<i>{ok ? "✓" : k + 1}</i></span>
                        <b>{r.curto}</b>
                        <small>{p.tipo === "no" ? (p.asc ? tr("Passiva de ascendência") : tr("Passiva da árvore")) + " · " : ""}{r.sub}</small>
                        <GanhoCurto dano={p.dano} vida={p.vida} />
                      </button>
                    );
                  })}
                </>}
            </div>
            <p className="regra sg-conta">
              {tr("Passivas: {0} de {1} iguais.", t.passivas[0], t.passivas[1])}{t.ascendencia[1] > 0 && " " + tr("Ascendência: {0} de {1}.", t.ascendencia[0], t.ascendencia[1])} {tr("{0} das suas não são do guia.", t.sobram)}
              {d && d.sem_efeito > 0 && tr(" Outras {0} passivas do guia não mudam nada na conta de hoje.", d.sem_efeito)}{d && d.depois > 0 && tr(" Mais {0} ficam para depois.", d.depois)}
            </p>
          </div>
        )}

        {qual === "evo" && evolucao ? <section className="atr-detalhe sg-solta" key="evo">{evolucao(vez.etapa)}</section>
          : qual === "notas" ? (
            <section className="atr-detalhe sg-solta" key="notas">
              <div className="atr-solucoes"><span className="rotulo">{tr("Notas de quem fez a build")}</span><p className="notas-do-guia">{g.notas}</p></div>
            </section>
          ) : qual === "pecas" && d ? <EquipamentoDoGuia key={vez.etapa} vez={vez} d={d} etapa={e.nome} painel={painel} versao={versao} verArvore={(p) => { vez.setPasso(p.id); verArvore(true); }} />
          : !d ? <section className="atr-detalhe sg-solta" aria-busy="true"><div className="esqueleto" /></section>
          : !aberto || !escolhida ? (
            <section className="atr-detalhe sg-solta">
              <div className="atr-solucoes"><p className="atr-vazio">{d.passou ? tr("Você já passou desta etapa.") : tr("Nenhuma passiva ou skill desta etapa muda a sua build agora. Veja o equipamento do guia.")}</p></div>
            </section>
          ) : (
            <section className="atr-detalhe" aria-live="polite">
              <div className="atr-veredito">
                <span className="rotulo">{aberto.rotulo}</span>
                <div className="sg-titulo">{aberto.figura}<h2>{aberto.titulo}</h2></div>
                <div className="sg-linha">
                  <div className="atr-nums">{aberto.nums.map(([v, r, c]) => <div key={r}><strong className={c}>{v}</strong><span>{r}</span></div>)}</div>
                  {aberto.acoes && <div className="acoes">{aberto.acoes}</div>}
                </div>
                {aberto.regra && <p className="atr-regra">{aberto.regra}</p>}
              </div>
              <div className="atr-abas" role="tablist">
                {aberto.abas.map((a) => (
                  <button key={a.id} role="tab" aria-selected={a.id === escolhida.id} onClick={() => setAba(a.id)}>{a.nome}{a.selo && a.selo[0] && <span className={"sg-selo " + (a.selo[1] && "sit-" + a.selo[1])}>{a.selo[0]}</span>}</button>
                ))}
              </div>
              <div className="atr-solucoes" key={qual + (daVez?.id ?? "") + escolhida.id}>{escolhida.corpo}</div>
            </section>
          )}
      </div>
    </section>
  );
}

/** Um suporte que a build usa: toque para ler o que ele faz. */
function SuporteDaBuild({ x }: { x: SuporteDoGuia }) {
  const [abre, setAbre] = useState(false);
  return (
    <li className={abre ? "aberto" : undefined}>
      <button aria-expanded={abre} onClick={() => setAbre(!abre)}>
        <span className={x.tem ? undefined : "falta-encaixe"}><Encaixe nome={x.pt} icone={x.icone} suporte /></span>
        <span className="quem"><b>{x.pt}</b>{x.pt !== x.nome && <small>{tr("no jogo: {0}", x.nome)}</small>}</span>
        <span className={x.fora ? "sit-atencao" : x.tem ? "sit-ok" : "sit-neutra"}>{x.fora ? tr("▲ não cai mais") : x.tem ? tr("✓ você tem") : tr("falta pôr")}</span>
        <span className="skill-abre" aria-hidden="true">{abre ? "−" : "+"}</span>
      </button>
      {abre && <div className="suporte-detalhe">
        <p>{x.descricao ?? tr("Sem descrição desta gema.")}</p>
        {x.fora && <p className="regra">{tr("Desde a versão 1.0 do jogo esta gema não pode mais ser obtida. Quem já tem continua usando; quem não tem precisa de outro suporte.")}</p>}
      </div>}
    </li>
  );
}

/** As skills do guia como na tela Personagem: a gema, os encaixes de suporte e, aberta, os suportes que mais rendem. */
function SkillsDoGuia({ vez, skills }: { vez: GuiaDaVez; skills: GemaDoGuia[] }) {
  const [aberta, setAberta] = useState<string | null>(null);
  const [outros, setOutros] = useState<Record<string, boolean>>({});  // só mede os outros suportes quando pedem
  return (
    <ul className="skills do-guia">
      {skills.map((s) => {
        const abre = aberta === s.nome, falta = s.suportes.filter((x) => !x.tem);
        return (
          <li key={s.nome} className={abre ? "aberta" : undefined}>
            <button className="skill-linha" aria-expanded={abre} onClick={() => setAberta(abre ? null : s.nome)}>
              <Encaixe nome={s.pt} icone={s.icone} grande />
              <span className="skill-nome">
                <b>{s.pt}</b>
                <small>{!s.suportes.length ? tr("sem suporte no guia") : !s.tem ? (s.suportes.length === 1 ? tr("1 suporte no guia") : tr("{0} suportes no guia", s.suportes.length)) : falta.length ? tr("faltam {0} de {1} suportes", falta.length, s.suportes.length) : tr("suportes iguais aos do guia")}</small>
                {s.suportes.length > 0 && <span className="encaixes" aria-label={tr("Suportes do guia: {0}", s.suportes.map((x) => x.pt + (x.tem ? "" : tr(" (falta)"))).join(", "))}>
                  {s.suportes.map((x) => <span key={x.nome} className={x.tem ? undefined : "falta-encaixe"}><Encaixe nome={x.pt} icone={x.icone} suporte /></span>)}
                </span>}
              </span>
              <span className={"skill-dano " + (s.tem ? "sit-ok" : "sit-neutra")}>{s.tem ? tr("✓ você tem") : tr("falta")}</span>
              <span className="skill-abre" aria-hidden="true">{abre ? "−" : "+"}</span>
            </button>
            {abre && (
              <div className="skill-detalhe">
                {s.descricao && <p>{s.descricao}</p>}
                <h3 className="secao-titulo">{tr("Suportes que a build usa")}</h3>
                {s.suportes.length > 0 ? <ul className="suportes-da-build">{s.suportes.map((x) => <SuporteDaBuild key={x.nome} x={x} />)}</ul>
                  : <p className="vazio">{tr("O guia não põe suporte nesta skill.")}</p>}
                <details className="mais-suportes" onToggle={(ev) => setOutros((o) => ({ ...o, [s.nome]: (ev.target as HTMLDetailsElement).open }))}>
                  <summary>{tr("Outros suportes que aumentam o dano dela")}</summary>
                  {!outros[s.nome] ? null : s.grupo && vez.build ? <SuportesRecomendados build={vez.build} grupo={s.grupo} />
                    : <p className="vazio">{tr("Equipe esta skill no jogo e salve a build no PoB2: aí o painel testa cada suporte nela.")}</p>}
                </details>
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

// --- na árvore ------------------------------------------------------------------------------------
/** O que a tela Árvore precisa para mostrar o guia por cima do desenho de sempre. */
export function useArvoreDoGuia(vez: GuiaDaVez, desfazer: (() => void) | null, voltar: (() => void) | null = null): ArvoreDoGuia | null {
  const { g, d, escolhido } = vez;
  if (!g) return null;
  const e = g.etapas[vez.etapa], t = e.tem;
  const deNo = vez.passos.filter((p): p is PassoDeNo => p.tipo === "no");
  const foco = escolhido && escolhido.tipo !== "skill" && escolhido.nos && escolhido.alvo !== null ? escolhido : null;
  return {
    nos: e.nos, sets: e.sets, etapa: vez.etapa, ocupado: vez.ocupado, marcar: vez.marcar,
    foco: foco ? { id: foco.alvo!, nos: foco.nos! } : null, voltar,
    largar: () => vez.setPasso(null),
    lateral: <>
      <div>
        <h1 className="titulo">{t.passivas[0]} {tr("de")} {t.passivas[1]}</h1>
        <p className="regra">{tr("passivas iguais às de")} {g.titulo}{g.etapas.length > 1 ? tr(", etapa {0}", e.nome) : ""}{tr(". Faltam")} {t.passivas[1] - t.passivas[0]} {tr("e sobram")} {t.sobram}{tr(". Você tem")} {g.livres === 1 ? tr("1 ponto livre") : tr("{0} pontos livres", Math.max(0, g.livres))}.</p>
      </div>
      {g.etapas.length > 1 && (
        <label className="campo"><span className="rotulo">{tr("Etapa da build")}</span>
          <select value={vez.etapa} onChange={(ev) => vez.setEtapa(Number(ev.target.value))}>
            {g.etapas.map((x, i) => <option key={i} value={i}>{x.nome}: {x.tem.pct}%{i === g.proxima ? tr(", sua próxima") : ""}</option>)}
          </select>
        </label>
      )}
      {foco && escolhido && (
        <div className="no-detalhe" aria-live="polite">
          <h3>{resumo(escolhido).curto}</h3>
          {escolhido.tipo === "no" && <ul>{escolhido.efeitos.map((x, i) => <li key={i}>{x}</li>)}</ul>}
          <p className="regra">{resumo(escolhido).sub}{escolhido.espera && ESPERA[escolhido.espera] ? `. ${primeira(ESPERA[escolhido.espera])}` : ""}.</p>
          <GanhoCurto dano={escolhido.dano} vida={escolhido.vida} />
          <div className="acoes">
            {escolhido.tipo === "no" && <button className="botao solido" disabled={vez.ocupado} onClick={() => vez.concluir(escolhido, true)}>{tr("Já pus no jogo")}</button>}
            <button className="botao" onClick={() => vez.setPasso(null)}>{tr("Fechar")}</button>
          </div>
        </div>
      )}
      {vez.erro && <p className="aviso" role="alert"><b>{tr("Não deu:")}</b> {vez.erro}</p>}
      <h3 className="secao">{tr("Próximas passivas")} {vez.medindo && d && <span className="rotulo">{tr("refazendo…")}</span>}</h3>
      {vez.erroDaMedida ? <p className="vazio">{vez.erroDaMedida}</p> : !d ? <div className="esqueleto" style={{ height: 180, flex: "none" }} aria-busy="true" aria-label={tr("Medindo as passivas")} />
        : deNo.length === 0 ? <p className="vazio">{d.passou ? tr("Você já passou desta etapa.") : tr("Nenhum notável desta etapa muda a sua build agora. Toque numa passiva em laranja para ver o caminho.")}</p>
        : <ol className="proximos">{deNo.map((p) => (
          <li key={p.id}>
            <button className={escolhido?.id === p.id ? "ativo" : undefined} onClick={() => vez.setPasso(p.id)}>
              <b>{p.nome}</b><span className="rotulo">{pontosTexto(p.pontos)}</span>
              <small>{[p.set ? tr("set {0} de armas", ROMANO[p.set]) : p.asc ? tr("ascendência") : null, p.espera && ESPERA[p.espera]].filter(Boolean).join(", ")} <GanhoCurto dano={p.dano} vida={p.vida} /></small>
            </button>
          </li>
        ))}</ol>}
      {desfazer && <button className="botao" disabled={vez.ocupado} onClick={desfazer}>{tr("Desfazer a última marca")}</button>}
      <p className="regra">{tr("Toque numa passiva que falta para ver o caminho do guia até ela. Você aloca no jogo e marca aqui.")}</p>
    </>,
  };
}
