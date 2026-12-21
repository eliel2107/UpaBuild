import { SuportesRecomendados } from "./Personagem";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Item, Painel } from "./tipos";
import type { ArvoreDados, ArvoreDoGuia } from "./Arvore";
import { pontosTexto } from "./Arvore";
import { emExalted } from "./Avaliar";
import { Arte, ArteDaPeca, Encaixe, LinkTrade, RESISTENCIAS, buscar, comArtigo, corDoGanho, enviar, nomeDoItem, pctComSinal } from "./base";
import { classe } from "./formato";
import { LOCAL, tr } from "./idioma";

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
interface PassoDeItem extends PassoBase {
  tipo: "item"; slot: string; item: Rotulos; nivel: number; liga: boolean; resistencias: Record<string, number>; falta: { atributo: string; pede: number; tem: number }[];
  nos: number[] | null; alvo: number | null; arma_junto: Rotulos | null; mods: string[]; por_mod: { mod: string; dano: number; vida: number }[];
  preco: number | null; trade: string | null; alternativas: Alternativa[];
}
interface PassoDeSkill extends PassoBase { tipo: "skill"; motivo: "principal" | "suportes" | "faltam"; gemas: GemaDoGuia[] }
export type Passo = PassoDeNo | PassoDeItem | PassoDeSkill;
interface Medida {
  nome: string; passou: boolean; passos: Passo[]; nao_copiar: PassoDeItem[]; skills: GemaDoGuia[]; sem_efeito: number; depois: number; livres: number; sem_dano: boolean;
}

const ROMANO = ["", "I", "II", "III"];
const lista = new Intl.ListFormat(LOCAL);
const PAGINAS = { mobalytics: "https://mobalytics.gg/poe-2/builds", ninja: "https://poe.ninja/poe2/builds" };
const NOME_DO_ATRIBUTO: Record<string, string> = { Str: tr("Força"), Dex: tr("Destreza"), Int: tr("Inteligência") };
const PECA: Record<string, string> = {
  "Weapon 1": tr("Arma"), "Weapon 2": tr("Mão secundária"), Helmet: tr("Elmo"), "Body Armour": tr("Peitoral"), Gloves: tr("Luvas"), Boots: tr("Botas"), Belt: tr("Cinto"),
  Amulet: tr("Amuleto"), "Ring 1": tr("Anel 1"), "Ring 2": tr("Anel 2"),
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
  trade: [tr("Procurar parecido no trade ↗"), tr("Procurar parecida no trade ↗"), tr("Procurar parecidas no trade ↗")],
};
const parecida = (slot: string, frase: keyof typeof PARECIDA, ...valores: string[]) =>
  PARECIDA[frase][genero(slot)].replace(/\{(\d+)\}/g, (_m, i: string) => valores[Number(i)] ?? "");

function resumo(p: Passo): { curto: string; sub: string; titulo: string } {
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
  return { curto: parecida(p.slot, "curto", peca), sub: `${p.item.base_pt ?? p.item.base}${pede}`, titulo: parecida(p.slot, "procure", peca.toLowerCase().replace(/ \d$/, "")) };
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

// --- etapas, usadas aqui e na árvore -------------------------------------------------------
export function Etapas({ vez }: { vez: GuiaDaVez }) {
  const g = vez.g!;
  if (g.etapas.length < 2) return null;
  return (
    <div className="etapas" role="group" aria-label={tr("Etapas da build")}>
      {g.etapas.map((e, i) => (
        <button key={i} aria-pressed={i === vez.etapa} onClick={() => vez.setEtapa(i)}>
          {e.nome}<small>{i === g.proxima ? tr("sua próxima, ") : ""}{e.tem.pct}{tr("% das passivas")}</small>
        </button>
      ))}
    </div>
  );
}

function ListaDePassos({ vez, passos }: { vez: GuiaDaVez; passos: Passo[] }) {
  return (
    <ol className="passos">
      {passos.map((p, i) => {
        const r = resumo(p), ok = vez.feitos.has(p.id);
        return (
          <li key={p.id}>
            <button className={ok ? "feito" : undefined} aria-current={vez.passo?.id === p.id ? "step" : undefined} onClick={() => vez.setPasso(p.id)}>
              <span className="num">{ok ? "✓" : i + 1}</span>
              <span className="quem"><b>{r.curto}</b><small>{r.sub}{p.espera && ESPERA[p.espera] && !ok ? `. ${primeira(ESPERA[p.espera])}` : ""}</small></span>
              <GanhoCurto dano={p.dano} vida={p.vida} liga={p.tipo === "item" && p.liga} />
            </button>
          </li>
        );
      })}
    </ol>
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

function PorQue({ p, livres }: { p: Passo; livres: number }) {
  let bom: React.ReactNode, contra: string[] = [], troca: React.ReactNode;
  if (p.tipo === "no") {
    bom = p.efeitos.length ? <ul className="mods">{p.efeitos.map((e, i) => <li key={i}><span>{e}</span></li>)}</ul> : <p>{tr("Sem descrição desta passiva.")}</p>;
    if (p.set) contra = [tr("O guia põe estes pontos no set {0}: eles só valem com essa arma na mão. Por isso o painel não mostra o ganho.", ROMANO[p.set])];
    const falta = p.pontos - livres;
    troca = p.asc ? tr("Cada provação dá 2 pontos de ascendência. Se você ainda não tem o ponto, faça a próxima provação.")
      : falta > 0 && !p.set ? tr("Você tem {0}. Suba de nível ou devolva {1} {2} que o guia não usa, em vermelho na árvore.", livres === 1 ? tr("1 ponto livre") : tr("{0} pontos livres", Math.max(0, livres)), falta, falta === 1 ? tr("passiva") : tr("passivas"))
      : tr("Passiva não tem substituta igual. Em A minha, na tela Árvore, o painel mostra o que mais rende por ponto.");
  } else if (p.tipo === "skill") {
    bom = <ul className="mods">{p.gemas.map((g) => <li key={g.nome}><span><b>{g.pt}.</b> {p.motivo === "faltam" ? g.descricao ?? tr("Sem descrição.") : tr("Suportes do guia: {0}.", lista.format(g.suportes.map((s) => s.pt)) || "nenhum")}</span></li>)}</ul>;
    contra = [{
      principal: tr("Com a gema em nível baixo o dano pode cair. Suba ela antes de largar a skill que você usa hoje."),
      suportes: tr("A conta troca todos os seus suportes pelos do guia. Se você só tem alguns, o ganho é menor."),
      faltam: tr("O cálculo não conta bônus que dependem de usar a skill na hora certa. Por isso elas aparecem sem número."),
    }[p.motivo]];
    troca = p.motivo === "suportes" ? tr("Na tela Personagem, abra a skill para ver quais suportes mais rendem com o que você tem.") : tr("Siga com as skills que você já tem enquanto junta as gemas.");
  } else {
    bom = <>
      {p.nos && <p>{tr("Sangue de Gigante deixa a sua arma de duas mãos caber numa mão só, e o escudo entra na outra.")}</p>}
      {p.arma_junto && <p>{tr("A sua arma ocupa as duas mãos. A conta usa")} {nomeDaPeca(p.arma_junto)}{tr(", a arma do guia, junto com esta peça.")}</p>}
      {p.por_mod.length ? <ul className="mods">{p.por_mod.map((m, i) => <li key={i}><span>{m.mod}</span><GanhoCurto dano={m.dano} vida={m.vida} /></li>)}</ul> : <p>{tr("O ganho vem da peça inteira, não de um mod só.")}</p>}
    </>;
    contra = contras(p);
    const chaves = p.item.unico ? [] : p.por_mod.slice(0, 2).map((m) => m.mod);
    troca = <>
      {chaves.length > 0 && <p>{parecida(p.slot, "comprar")} <b>{lista.format(chaves)}</b>.</p>}
      {p.nos && p.falta.length > 0 && <p>{tr("Enquanto faltarem atributos, siga com a arma de duas mãos sem escudo. Força e Destreza podem vir de anel, amuleto e das passivas de atributo.")}</p>}
      {p.alternativas.length > 0 ? <><h4>{tr("Dá para usar no lugar, hoje")}</h4><Substitutos lista={p.alternativas} /></>
        : !p.nos && !p.arma_junto && <p>{tr("Nenhum único do mesmo tipo, no seu nível e até 1 Divine, deixa a sua build melhor.")}</p>}
    </>;
  }
  return (
    <div className="bloco porques">
      <div><h3 className="secao-titulo">{tr("Por que é bom")}</h3>{bom}</div>
      <div>
        <h3 className="secao-titulo">{tr("O que pesa contra")}</h3>
        {contra.length ? <ul className="mods">{contra.map((c) => <li key={c}><span>{c}</span></li>)}</ul> : <p>{tr("Nada relevante")}{p.tipo === "item" ? tr(": nenhuma resistência cai 5% ou mais") : ""}.</p>}
      </div>
      <div className="larga"><h3 className="secao-titulo">{tr("Se ainda não dá para você")}</h3>{typeof troca === "string" ? <p>{troca}</p> : troca}</div>
    </div>
  );
}

function Detalhe({ p, vez, painel, versao, verArvore }: { p: Passo; vez: GuiaDaVez; painel: Painel; versao: string; verArvore: () => void }) {
  const r = resumo(p), feito = vez.feitos.has(p.id);
  const minha: Item | null = p.tipo === "item" ? painel.slots.find((s) => s.slot === p.slot)?.item ?? null : null;
  const meus = new Set(minha ? [...minha.implicitos, ...minha.mods].map(semAcentoNumero) : []);
  return (
    <>
      <section className="bloco passo-aberto" id="passo-aberto">
        <div className="figura">
          {p.tipo === "no" ? <b>{p.pontos}<small>{p.pontos === 1 ? "ponto" : "pontos"}</small></b>
            : p.tipo === "skill" ? <span className="figura-gemas">{p.gemas.slice(0, 4).map((g) => <Encaixe key={g.nome} nome={g.pt} icone={g.icone} grande />)}</span> : <ImagemDoItem i={p.item} />}
        </div>
        <div>
          <h2 className={"placa media" + (p.espera || feito ? " neutra" : "")}>{feito ? tr("Feito: {0}", r.curto) : r.titulo}</h2>
          <dl className="numeros">
            <div><dt>{tr("Dano")}{vez.g?.principal_pt ? ` de ${vez.g.principal_pt}` : ""}</dt><dd className={p.dano === null ? "sit-neutra" : corDoGanho(p.dano)}>{p.dano === null ? tr("sem medida") : p.dano ? pctComSinal(p.dano) : tr("não muda")}</dd></div>
            <div><dt>{tr("Vida efetiva")}</dt><dd className={p.vida === null ? "sit-neutra" : corDoGanho(p.vida)}>{p.vida === null ? tr("sem medida") : p.vida ? pctComSinal(p.vida) : tr("não muda")}</dd></div>
            {p.tipo === "item" && p.preco !== null && <div><dt>{tr("Preço")}</dt><dd>{emExalted(p.preco)}<small>{tr("referência do poe.ninja")}</small></dd></div>}
          </dl>
          <div className="acoes">
            {feito ? <button className="botao" disabled={vez.ocupado} onClick={() => vez.concluir(p, false)}>{tr("Ainda não fiz")}</button>
              : <button className="botao solido" disabled={vez.ocupado} onClick={() => vez.concluir(p, true)}>{p.tipo === "no" ? tr("Já pus no jogo") : tr("Já fiz")}</button>}
            {p.tipo !== "skill" && p.nos && <button className="botao" onClick={verArvore}>{tr("Ver na árvore")}</button>}
            {p.tipo === "item" && p.trade && <LinkTrade className="botao" href={p.trade}>{p.item.unico ? tr("Ver no trade ↗") : parecida(p.slot, "trade")}</LinkTrade>}
          </div>
          {p.tipo === "item" && <p className="regra">{tr("As contas usam a sua build salva: depois de equipar, atualize o personagem para os números acompanharem.")}</p>}
        </div>
      </section>
      <PorQue p={p} livres={vez.d?.livres ?? 0} />
      {p.tipo === "item" && (
        <details className="bloco comparar">
          <summary>{tr("Comparar a sua peça com a do guia")}</summary>
          <div className="par">
            <div>
              <h3>{tr("A sua")}</h3>
              {minha ? <><div className="peca-curta"><ArteDaPeca build={painel.build!.arquivo} versao={versao} slot={p.slot} /><p>{nomeDoItem(minha)}<small className="rotulo"> {minha.base_pt ?? minha.base}</small></p></div>
                <ul className="mods">{[...minha.implicitos, ...minha.mods].map((m, i) => <li key={i}><span>{m}</span></li>)}</ul></> : <p className="vazio">{tr("Você não usa nada neste lugar.")}</p>}
            </div>
            <div>
              <h3>{tr("A do guia")}</h3>
              <div className="peca-curta"><ImagemDoItem i={p.item} /><p>{nomeDaPeca(p.item)}{p.item.unico && <small className="rotulo"> {p.item.base_pt}</small>}</p></div>
              <ul className="mods">{p.mods.map((m, i) => <li key={i}><span>{m}</span>{meus.has(semAcentoNumero(m)) && <span className="sit-ok">{tr("a sua tem")}</span>}</li>)}</ul>
            </div>
          </div>
        </details>
      )}
    </>
  );
}

// --- a tela ---------------------------------------------------------------------------------------
export function TelaSeguir({ vez, abrir, painel, versao, verArvore }: { vez: GuiaDaVez; abrir: (arquivo: string) => void; painel: Painel; versao: string; verArvore: (comPasso: boolean) => void }) {
  const [renomeia, setRenomeia] = useState(false);
  const [naLista, setNaLista] = useState(false);  // abriu Minhas builds com uma build já seguida
  const [adiciona, setAdiciona] = useState(false);  // abriu "Adicionar outra build"
  const { g, d, passos } = vez;
  useEffect(() => { if (vez.nova) setAdiciona(false); }, [vez.nova]);  // chegou: mostra onde ela ficou
  const adicionar = () => { vez.esquecerNova(); setAdiciona(true); document.querySelector(".conteudo")?.scrollTo(0, 0); };
  if (g === undefined) return <div className="esqueleto" style={{ height: 320 }} aria-busy="true" aria-label={tr("Procurando a build que você segue")} />;
  // Build nova ligada ao personagem aberto: os passos dela já aparecem. Nos outros casos a lista diz o que aconteceu.
  const chegou = vez.nova && vez.nova.id !== g?.id;
  if (adiciona && !vez.nova) return (
    <div className="coluna">
      <div className="acoes" style={{ margin: 0 }}><button className="botao" onClick={() => setAdiciona(false)}>{tr("Voltar sem adicionar")}</button></div>
      <Trazer vez={vez} primeira={false} />
    </div>
  );
  if (g === null || naLista || chegou) return <MinhasBuilds vez={vez} abrir={abrir} adicionar={adicionar} voltar={g && (() => { setNaLista(false); vez.esquecerNova(); })} />;
  const e = g.etapas[vez.etapa], t = e.tem, pela = passos.filter((p) => !vez.feitos.has(p.id)).length;
  const barras = ([[tr("Passivas"), t.passivas], [tr("Ascendência"), t.ascendencia], [tr("Skills"), t.skills], [tr("Suportes"), t.suportes]] as const).filter(([, [, b]]) => b > 0);
  const abrirPasso = () => requestAnimationFrame(() => document.getElementById("passo-aberto")?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "nearest" }));
  return (
    <>
      <section className="cabeca-do-guia">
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
          {!renomeia && <button className="botao" onClick={() => setRenomeia(true)}>{tr("Renomear")}</button>}
          <button className="botao" onClick={adicionar}>{tr("Adicionar outra build")}</button>
          <button className="botao" onClick={() => { vez.esquecerNova(); setNaLista(true); }}>{tr("Minhas builds")}{vez.guardadas && vez.guardadas.builds.length > 1 ? ` (${vez.guardadas.builds.length})` : ""}</button>
        </div>
      </section>
      {g.outra_classe && <p className="aviso"><b>{tr("Outra classe.")}</b> {tr("Esta build é de")} {classe(g.classe)}{tr(". As passivas e muitas peças não servem para o seu personagem.")}</p>}
      {g.outra_ascendencia && <div className="aviso"><b>{tr("Ascendência do guia:")} {g.outra_ascendencia.nome}.</b> {g.outra_ascendencia.minha ? tr("O seu personagem é {0}, então os pontos dela não entram na conta.", g.outra_ascendencia.minha) : tr("Escolha essa ao terminar a primeira provação.")}
        {g.outra_ascendencia.etapas[vez.etapa].length > 0 && <ul>{g.outra_ascendencia.etapas[vez.etapa].map((n) => <li key={n.nome}><b>{n.nome}:</b> {n.efeitos.join(". ")}</li>)}</ul>}</div>}
      {g.fora > 0 && <p className="aviso"><b>{tr("Ficou coisa de fora.")}</b> {g.fora === 1 ? tr("Um item ou passiva do guia não foi reconhecido") : tr("{0} itens ou passivas do guia não foram reconhecidos", g.fora)} {tr("nesta versão do jogo.")}</p>}
      {vez.erro && <p className="aviso" role="alert"><b>{tr("Não deu:")}</b> {vez.erro}</p>}
      <Etapas vez={vez} />
      {g.etapas.length === 1 && <p className="bloco aviso-do-codigo">{tr("Esta build veio sem etapas: só a versão final. O painel põe os passos na ordem do que mais rende para você hoje.")}</p>}

      <section className="grade">
        <div className="bloco" aria-busy={vez.medindo}>
          {vez.erroDaMedida ? <p role="alert">{vez.erroDaMedida}</p>
            : !d ? <><h2>{tr("Medindo no seu personagem…")}</h2><p className="sub">{tr("Na primeira vez leva alguns segundos por etapa.")}</p><div className="esqueleto" style={{ height: 260, marginTop: 16 }} /></>
            : d.passou ? <><h2>{tr("Você já passou desta etapa")}</h2><p className="sub">{tr("Você tem")} {t.passivas[0]} {tr("das")} {t.passivas[1]} {tr("passivas dela, e os itens são de nível baixo.")}</p>
              {vez.etapa !== g.proxima && <div className="acoes"><button className="botao solido" onClick={() => vez.setEtapa(g.proxima)}>{tr("Ir para")} {g.etapas[g.proxima].nome}</button></div>}</>
            : <>
              <header><h2>{pela === 0 ? tr("Tudo feito nesta etapa") : pela === 1 ? tr("1 passo pela frente") : tr("{0} passos pela frente", pela)}</h2>{vez.medindo && <span className="rotulo" role="status">{tr("refazendo as contas…")}</span>}</header>
              <div onClick={abrirPasso}><ListaDePassos vez={vez} passos={passos} /></div>
              <p className="regra">
                {tr("Primeiro as passivas que cabem nos seus pontos, depois as peças que mais rendem e, no fim, o que ainda pede ponto, nível ou atributo.")}
                {d.sem_efeito > 0 && tr(" Outras {0} passivas do guia não mudam nada na conta de hoje.", d.sem_efeito)}{d.depois > 0 && tr(" Mais {0} ficam para depois.", d.depois)}
              </p>
            </>}
        </div>
        <div className="bloco">
          <h2>{tr("Quanto já está igual")}</h2>
          <dl className="iguais">
            {barras.map(([nome, [a, b]]) => <div key={nome}><dt>{nome}</dt><dd>{a} {tr("de")} {b}</dd><span className="trilho" aria-hidden="true"><i style={{ width: `${(100 * a) / b}%` }} /></span></div>)}
          </dl>
          <div className="acoes"><button className="botao" onClick={() => verArvore(false)}>{tr("Ver na árvore")}</button></div>
          <p className="regra">{tr("Faltam")} {t.passivas[1] - t.passivas[0]} {tr("passivas, e")} {t.sobram} {tr("das suas não são do guia.")}</p>
        </div>
      </section>

      {d?.sem_dano && !d.passou && <p className="aviso"><b>{tr("Sem dano para comparar.")}</b> {g.principal_pt} {tr("não funciona com a arma que você usa hoje. Troque a arma primeiro ou escolha outra skill em “Medir o dano de”.")}</p>}
      {d && vez.passo && <Detalhe key={vez.passo.id} p={vez.passo} vez={vez} painel={painel} versao={versao} verArvore={() => { vez.setPasso(vez.passo!.id); verArvore(true); }} />}

      {d && d.nao_copiar.length > 0 && (
        <section className="bloco">
          <h2>{tr("O que não copiar do guia")}</h2>
          <p className="sub">{tr("Hoje a sua peça é melhor que estas, ou quase igual.")}</p>
          {d.nao_copiar.map((p) => {
            const c = contras(p);
            return (
              <details className="nao-copiar" key={p.id}>
                <summary><span><b>{PECA[p.slot]}</b><small>{nomeDaPeca(p.item)}</small></span><GanhoCurto dano={p.dano} vida={p.vida} /></summary>
                <div>
                  <p>{c.length ? c.join(" ") : tr("Dá quase o mesmo que {0} que você usa.", comArtigo(p.slot))}</p>
                  {p.alternativas.length > 0 ? <><h4>{tr("Melhor que as duas, no seu nível")}</h4><Substitutos lista={p.alternativas} /></> : <p className="regra">{tr("Nenhum único do mesmo tipo, no seu nível e até 1 Divine, fica melhor que a sua.")}</p>}
                </div>
              </details>
            );
          })}
        </section>
      )}

      {d && (
        <section className="bloco">
          <h2>Skills {g.etapas.length > 1 ? tr("desta etapa") : tr("da build")}</h2>
          <p className="sub">{tr("Os encaixes apagados são suportes do guia que você ainda não pôs. Toque numa skill para ver os suportes e quais deixam ela mais forte.")}</p>
          <SkillsDoGuia vez={vez} skills={d.skills} />
        </section>
      )}
      {g.notas && <details className="bloco comparar"><summary>{tr("Notas de quem fez a build")}</summary><p className="notas-do-guia">{g.notas}</p></details>}
      <p className="rodape">{tr("Cada ganho é medido sozinho no seu personagem de hoje, então eles não se somam. O guia não traz explicações: os motivos e os substitutos saem dessa conta. Joias, frascos e patuás não são comparados.")}</p>
    </>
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
export function useArvoreDoGuia(vez: GuiaDaVez, desfazer: (() => void) | null): ArvoreDoGuia | null {
  const { g, d, escolhido } = vez;
  if (!g) return null;
  const e = g.etapas[vez.etapa], t = e.tem;
  const deNo = vez.passos.filter((p): p is PassoDeNo => p.tipo === "no");
  const foco = escolhido && escolhido.tipo !== "skill" && escolhido.nos && escolhido.alvo !== null ? escolhido : null;
  return {
    nos: e.nos, sets: e.sets, etapa: vez.etapa, ocupado: vez.ocupado, marcar: vez.marcar,
    foco: foco ? { id: foco.alvo!, nos: foco.nos! } : null,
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
