import { useEffect, useState } from "react";
import type { Painel } from "./tipos";
import { num } from "./formato";
import { ATRIBUTOS, ArteDaPeca, Encaixe, GOLPES, RESISTENCIAS, buscar, corDoGanho, enviar, medida, nomeDoItem, pct, type Motor } from "./base";
import { BonusDaCampanha } from "./Campanha";
import { tr } from "./idioma";

interface SkillMedida {
  grupo: number; nome: string; nivel: number; principal: boolean; tem_dano: boolean; maximo: boolean; dano?: number; icone?: string | null;
  pt?: string; descricao?: string | null; pede_nivel?: number; pode: boolean; dano_principal?: number; dano_proprio?: number; vida?: number; spirit?: number; ganho: number;
}

interface SkillsDados { disponivel: boolean; motivo?: string; nivel: number; skills: SkillMedida[] }

interface SuporteMedido { nome: string; pt?: string; icone?: string | null; descricao?: string | null; ganho: number; pede_nivel: number; pode: boolean; linhagem?: boolean }

interface SuportesDados { disponivel: boolean; motivo?: string; dano: number; suportes: SuporteMedido[]; testados: number; melhoram: number }

function ganhoDaSkill(s: SkillMedida): string {
  const partes = [];
  if ((s.dano_principal ?? 0) > 0.05) partes.push((s.principal ? tr("+{0} dano", pct(s.dano_principal!)) : tr("+{0} no dano da principal", pct(s.dano_principal!))));
  if ((s.dano_proprio ?? 0) > 0.05) partes.push(tr("+{0} no dano dela", pct(s.dano_proprio!)));
  if ((s.vida ?? 0) > 0.05) partes.push(tr("+{0} vida efetiva", pct(s.vida!)));
  if ((s.vida ?? 0) < -0.05) partes.push(tr("−{0} vida efetiva", pct(-s.vida!)));
  if ((s.spirit ?? 0) < -0.5) partes.push(tr("{0} de espírito", num(s.spirit!)));
  return partes.join(", ") || tr("o PoB2 não mede ganho de dano nem de vida");
}

export function SuportesRecomendados({ build, grupo }: { build: string; grupo: number }) {
  const [dados, setDados] = useState<SuportesDados | null>(null);
  useEffect(() => {
    let vivo = true;
    setDados(null);
    buscar<SuportesDados>(`/api/skills/suportes?build=${encodeURIComponent(build)}&grupo=${grupo}`)
      .then((d) => vivo && setDados(d))
      .catch(() => vivo && setDados({ disponivel: false, motivo: tr("o motor não respondeu"), dano: 0, suportes: [], testados: 0, melhoram: 0 }));
    return () => { vivo = false; };
  }, [build, grupo]);
  if (!dados) return <div className="esqueleto" style={{ height: 120 }} aria-busy="true" aria-label={tr("Testando cada suporte no PoB2; leva alguns segundos")} />;
  if (!dados.disponivel) return <p className="vazio">{tr("Motor do PoB2 desligado:")} {dados.motivo}.</p>;
  if (dados.suportes.length === 0) {
    return <p className="vazio">{dados.dano > 0 ? tr("Nenhum dos {0} suportes que servem nesta skill aumentou o dano dela no cálculo do PoB2.", dados.testados) : tr("O PoB2 não calcula dano para esta skill, então não há como ordenar suportes por ganho.")}</p>;
  }
  return (
    <>
      <ul className="suportes-rec">
        {dados.suportes.map((s) => (
          <li key={s.nome} className={s.pode ? undefined : "bloqueado"}>
            <Encaixe nome={s.pt ?? s.nome} icone={s.icone} suporte />
            <span className="quem">
              <b>{s.pt ?? s.nome}{s.linhagem && <span className="rotulo"> {tr("linhagem")}</span>}</b>
              {s.pt && s.pt !== s.nome && <small>{tr("no jogo:")} {s.nome}</small>}
              {s.descricao && <small>{s.descricao}</small>}
              {!s.pode && <small className="sit-neutra">{tr("Pede nível")} {s.pede_nivel}</small>}
            </span>
            <span className="mono sit-ok">+{pct(s.ganho)}</span>
          </li>
        ))}
      </ul>
      <p className="regra">
        {dados.testados} {tr("suportes servem nesta skill;")} {dados.melhoram} {tr("aumentam o dano dela. Cada um foi testado sozinho, num encaixe a mais, com a build como está. Suporte de linhagem é raro e caro. O ganho de sangramento e veneno depende do inimigo aguentar o tempo todo do efeito.")}
      </p>
    </>
  );
}

/** Uma medida do topo: o que o personagem tem. Cada uma abre as peças de onde ela vem. */
interface Card { id: string; nome: string; valor: string; nota: string; situacao: string; cor: string; titulo: React.ReactNode; cheio?: number; chave?: string; tipo?: "pct" | "dec" }

function cardsDe(painel: Painel): Card[] {
  const b = painel.build!, s = b.stats, cap = painel.cap_resistencia, livre = s.SpiritUnreserved ?? 0;
  const golpes = GOLPES.filter((g) => g.stat in s), fraco = golpes.reduce<typeof golpes[number] | null>((a, g) => (!a || s[g.stat] < s[a.stat] ? g : a), null);
  const falta = ATRIBUTOS.filter((a) => (s[a.stat] ?? 0) < (s["Req" + a.stat] ?? 0));
  const escudo = (s.EnergyShield ?? 0) > (s.Armour ?? 0), mana = s.ManaUnreserved ?? s.Mana ?? 0, dano = s.CombinedDPS ?? s.TotalDPS ?? 0;
  return [
    ...RESISTENCIAS.map((r): Card => {
      const v = s[r.stat] ?? 0, caos = r.stat === "ChaosResist", ok = v >= cap, sit = ok ? "sit-ok" : caos ? "sit-neutra" : cap - v >= 30 ? "sit-erro" : "sit-atencao";
      return {
        id: r.stat, nome: r.nome, valor: `${num(v)}%`, tipo: "pct", cor: r.cor, chave: r.stat, cheio: Math.max(0, Math.min(100, (100 * v) / cap)), situacao: sit,
        nota: ok ? tr("✓ No limite") : caos ? tr("Faltam {0} (opcional)", num(cap - v)) : tr("✕ Faltam {0}", num(cap - v)),
        titulo: ok ? tr("{0} está no limite de {1}%.", r.nome, num(cap)) : <>{r.nome} <em className={sit}>{num(v)}%</em>{tr(": faltam {0} para o limite.", num(cap - v))}</>,
      };
    }),
    { id: "Life", nome: tr("Vida"), valor: "Life" in s ? num(s.Life) : tr("sem dado"), cor: "var(--erro)", chave: "Life", nota: tr("{0} de regeneração", num(s.LifeRegenRecovery ?? 0)), situacao: "sit-neutra",
      titulo: tr("{0} de vida, com {1} de regeneração por segundo.", num(s.Life ?? 0), num(s.LifeRegenRecovery ?? 0)) },
    ...(fraco ? [{ id: "golpe", nome: tr("Golpe máximo"), valor: num(s[fraco.stat]), cor: fraco.cor, chave: fraco.stat, nota: tr("ponto fraco: {0}", fraco.nome.toLowerCase()), situacao: "sit-neutra",
      titulo: <>{tr("O ponto fraco é {0}: você aguenta um golpe de", fraco.nome.toLowerCase())} <em className="sit-atencao">{num(s[fraco.stat])}</em>.</> } as Card] : []),
    escudo ? { id: "EnergyShield", nome: tr("Escudo"), valor: num(s.EnergyShield), cor: "var(--gelo)", chave: "EnergyShield", nota: tr("Evasão {0}", num(s.Evasion ?? 0)), situacao: "sit-neutra",
        titulo: tr("{0} de escudo de energia e {1} de evasão.", num(s.EnergyShield), num(s.Evasion ?? 0)) }
      : { id: "Armour", nome: tr("Armadura"), valor: num(s.Armour ?? 0), cor: "var(--texto-2)", chave: "Armour", nota: tr("Evasão {0}", num(s.Evasion ?? 0)), situacao: "sit-neutra",
        titulo: tr("{0} de armadura e {1} de evasão.", num(s.Armour ?? 0), num(s.Evasion ?? 0)) },
    { id: "Mana", nome: tr("Mana"), valor: num(mana), cor: "var(--gelo)", chave: "Mana", nota: tr("{0} de regeneração", num(s.ManaRegenRecovery ?? 0)), situacao: "sit-neutra",
      titulo: tr("{0} de mana livre, com {1} de regeneração por segundo.", num(mana), num(s.ManaRegenRecovery ?? 0)) },
    { id: "Spirit", nome: tr("Espírito"), valor: num(livre), cor: "var(--caos)", chave: "Spirit", nota: livre < 0 ? tr("✕ Passou dos {0}", num(s.Spirit ?? 0)) : tr("livres de {0}", num(s.Spirit ?? 0)), situacao: livre < 0 ? "sit-erro" : "sit-neutra",
      titulo: livre < 0 ? tr("O espírito passou do limite em {0}.", num(-livre)) : tr("{0} de espírito livre, de {1}.", num(livre), num(s.Spirit ?? 0)) },
    { id: "atributos", nome: tr("Atributos"), valor: ATRIBUTOS.map((a) => num(s[a.stat] ?? 0)).join(" · "), cor: "var(--texto-2)", situacao: falta.length ? "sit-erro" : "sit-neutra",
      nota: falta.length ? "✕ " + falta.map((a) => tr("{0} {1} de {2}", a.nome.toLowerCase(), num(s[a.stat] ?? 0), num(s["Req" + a.stat]))).join(", ") : tr("✓ tudo atendido"),
      titulo: falta.length ? <><em className="sit-erro">{falta.map((a) => tr("{0} {1} de {2}", a.nome, num(s[a.stat] ?? 0), num(s["Req" + a.stat]))).join(", ")}</em>{tr(": alguma gema ou item fica desativado.")}</> : tr("Força, destreza e inteligência atendem tudo o que você usa.") },
    { id: "CombinedDPS", nome: tr("Dano/s"), valor: num(dano), tipo: "dec", cor: "var(--brasa)", chave: "CombinedDPS", nota: b.skill_principal ?? tr("skill principal"), situacao: "sit-neutra",
      titulo: b.skill_principal ? tr("{0} de dano por segundo com {1}.", num(dano), b.skill_principal) : tr("{0} de dano por segundo.", num(dano)) },
  ];
}

/** De quais peças vem uma medida: a build calculada pelo PoB2 com e sem cada peça. */
function DeOndeVem({ painel, motor, card }: { painel: Painel; motor: Motor | null; card: Card }) {
  const b = painel.build!;
  if (motor?.disponivel === false) return <p className="atr-vazio">{tr("Sem o motor do PoB2 não dá para medir peça por peça:")} {motor.motivo}.</p>;
  const pecas = painel.slots.filter((p) => p.item).map((p) => ({ p, v: motor?.valor?.[p.slot]?.[card.chave!] ?? 0 })).sort((x, y) => y.v - x.v);
  const maior = Math.max(1, ...pecas.map((x) => Math.abs(x.v)));
  return (
    <div className="pecas-da-medida" style={{ "--cor": card.cor } as React.CSSProperties}>
      <p className="atr-conclusao">{!motor ? tr("medindo com o PoB2…") : tr("{0} das peças", medida(pecas.reduce((n, x) => n + x.v, 0), card.tipo, true))}</p>
      <ul>
        {pecas.map(({ p, v }) => {
          const nada = Math.abs(v) < 0.005;
          return (
            <li key={p.slot} className={nada ? "nada" : undefined}>
              <span className="arte"><ArteDaPeca build={b.arquivo} versao={b.modificado} slot={p.slot} /></span>
              <span className="quem"><b>{p.rotulo}</b><small>{nomeDoItem(p.item!)}</small></span>
              <span className={"mono " + corDoGanho(v)}>{!motor ? "…" : nada ? tr("não dá") : medida(v, card.tipo, true)}</span>
              <span className="trilho" aria-hidden="true"><i style={{ width: `${(Math.abs(v) / maior) * 100}%` }} /></span>
            </li>
          );
        })}
      </ul>
      <p className="atr-regra">{tr("Quanto a build perde se você tirar cada peça. O resto vem da árvore, dos atributos e da campanha. O que passa do limite não aparece aqui.")}</p>
    </div>
  );
}

function PorTipoDeGolpe({ stats }: { stats: Record<string, number> }) {
  const linhas = GOLPES.filter((g) => g.stat in stats).map((g) => ({ ...g, v: stats[g.stat] }));
  const maior = Math.max(1, ...linhas.map((l) => l.v)), menor = Math.min(...linhas.map((l) => l.v));
  return (
    <>
      <p className="atr-conclusao">{tr("Dano de uma pancada só, com a vida cheia. O menor é o que mata.")}</p>
      {linhas.map((l) => (
        <div className="golpe" key={l.stat}>
          <span>{l.nome}</span>
          <span className="trilho" style={{ "--cor": l.cor } as React.CSSProperties}><i style={{ width: `${(l.v / maior) * 100}%` }} /></span>
          <span className={"mono" + (l.v === menor ? " sit-erro" : "")}>{num(l.v)}</span>
        </div>
      ))}
    </>
  );
}

function TemEPedem({ painel, motor }: { painel: Painel; motor: Motor | null }) {
  const stats = painel.build!.stats;
  const dasPecas = painel.slots.filter((p) => p.item).map((p) => ({ p, v: ATRIBUTOS.filter((a) => motor?.valor?.[p.slot]?.[a.stat]).map((a) => `${medida(motor!.valor![p.slot][a.stat], undefined, true)} ${a.nome.toLowerCase()}`) })).filter((x) => x.v.length);
  return (
    <>
      <dl className="placar">
        {ATRIBUTOS.map((a) => {
          const tem = stats[a.stat] ?? 0, pede = stats["Req" + a.stat] ?? 0, falta = tem < pede;
          return <div key={a.stat}><dt>{a.nome}</dt><dd className={falta ? "sit-erro" : undefined}>{num(tem)}<small className={falta ? "sit-erro" : undefined}>{falta ? tr("✕ faltam {0}", num(pede - tem)) : pede ? tr("pedem {0}", num(pede)) : tr("nada pede")}</small></dd></div>;
        })}
      </dl>
      <p className="atr-regra" style={{ marginTop: 12 }}>{tr("\"Pedem\" é o maior requisito entre as suas gemas e peças.")}</p>
      {dasPecas.length > 0 && <><h3 className="secao-titulo" style={{ marginTop: 14 }}>{tr("O que vem das peças")}</h3><ul className="mods">{dasPecas.map(({ p, v }) => <li key={p.slot}><span>{p.rotulo}</span><span>{v.join(", ")}</span></li>)}</ul></>}
    </>
  );
}

type Abas = { id: string; nome: string; corpo: React.ReactNode }[];

export function TelaPersonagem({ painel, motor, versao, aoMudar, verEquipamento, verAtributos }: {
  painel: Painel; motor: Motor | null; versao: string; aoMudar: () => void; verEquipamento: () => void; verAtributos: () => void;
}) {
  const b = painel.build!;
  const [dados, setDados] = useState<SkillsDados | null>(null);
  const [aberto, setAberto] = useState<string | null>(null);  // "s" + grupo, "c" + card, ou "campanha"; nulo = a skill que mede o dano
  const [aba, setAba] = useState<string | null>(null);
  const [trocando, setTrocando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [testar, setTestar] = useState<Record<number, boolean>>({});  // os suportes só são testados quando pedem: a conta ocupa o PoB2 por um tempo
  useEffect(() => {
    let vivo = true;
    setDados(null); setTestar({});
    buscar<SkillsDados>(`/api/skills?build=${encodeURIComponent(b.arquivo)}`)
      .then((d) => vivo && setDados(d))
      .catch(() => vivo && setDados({ disponivel: false, motivo: tr("o motor não respondeu"), nivel: 0, skills: [] }));
    return () => { vivo = false; };
  }, [b.arquivo, versao]);
  useEffect(() => { setAberto(null); setAba(null); }, [b.arquivo]);
  const medirPor = async (grupo: number) => {
    setTrocando(true); setErro(null);
    try { await enviar("/api/skills/principal", { build: b.arquivo, grupo }); aoMudar(); }
    catch (e) { setErro(e instanceof Error ? e.message : tr("Não deu para trocar.")); }
    setTrocando(false);
  };
  const suportes = (grupo: number) => (b.skills[grupo - 1]?.gemas ?? []).filter((x) => x.suporte && x.nome.trim());
  const skills = dados?.skills ?? [], cards = cardsDe(painel);
  const melhor = skills.find((s) => s.pode && (s.ganho > 0.05 || (s.dano_proprio ?? 0) > 0.05));
  const principal = skills.find((s) => s.principal);
  const maisForte = skills.reduce<SkillMedida | null>((a, s) => ((s.dano ?? 0) > (a?.dano ?? 0) ? s : a), null);
  const { recompensas } = painel.campanha, pegas = recompensas.filter((r) => r.marcada !== null).length;
  const chave = (s: SkillMedida) => "s" + s.grupo;
  const qual = aberto ?? (principal ? chave(principal) : skills[0] ? chave(skills[0]) : "c" + cards[0].id);
  const skill = skills.find((s) => chave(s) === qual), card = cards.find((c) => "c" + c.id === qual);
  const abrir = (id: string) => { setAberto(id); setAba(null); };
  const praAtributos = <p className="pg-ir"><button className="atr-ver" onClick={verAtributos}>{tr("O que melhora isto: abrir na tela Atributos →")}</button></p>;

  let rotulo: React.ReactNode = null, figura: React.ReactNode = null, titulo: React.ReactNode = null, nums: [string, string, string?][] = [], acoes: React.ReactNode = null, abas: Abas = [];
  if (skill) {
    const sup = suportes(skill.grupo), comDano = skill.tem_dano && (skill.dano ?? 0) > 0, nome = skill.pt ?? skill.nome;
    rotulo = <>Skill{skill.principal ? " · " + tr("mede o dano em todas as telas") : ""}</>;
    figura = <Encaixe nome={nome} icone={skill.icone} grande />;
    titulo = comDano ? <>{nome} {tr("dá")} <em className={skill.principal ? "sit-ok" : "sit-neutra"}>{num(skill.dano!)}</em> {tr("de dano por segundo.")}</> : tr("{0}: o PoB2 não mede dano para esta skill.", nome);
    nums = [[comDano ? num(skill.dano!) : "—", tr("dano por segundo")], [String(skill.nivel), tr("nível da gema")], [String(sup.length), sup.length === 1 ? tr("suporte") : tr("suportes")]];
    acoes = comDano && !skill.principal ? <button className="botao solido" disabled={trocando} onClick={() => medirPor(skill.grupo)}>{trocando ? tr("Refazendo os números…") : tr("Medir o painel por esta skill")}</button> : null;
    abas = [
      { id: "suportes", nome: tr("Suportes"), corpo: <>
        <h3 className="secao-titulo">{tr("Suportes equipados")}</h3>
        {sup.length ? <ul className="pg-equipados">{sup.map((x, i) => <li key={i}><Encaixe nome={x.pt ?? x.nome} icone={x.icone} suporte />{x.pt ?? x.nome}</li>)}</ul> : <p className="atr-vazio">{tr("Nenhum suporte nesta skill.")}</p>}
        <h3 className="secao-titulo">{tr("Suportes que mais aumentam o dano dela")}</h3>
        {testar[skill.grupo] ? <SuportesRecomendados build={b.arquivo} grupo={skill.grupo} />
          : <><div className="acoes" style={{ margin: "4px 0 8px" }}><button className="botao" onClick={() => setTestar((x) => ({ ...x, [skill.grupo]: true }))}>{tr("Testar os suportes nesta skill")}</button></div>
            <p className="atr-regra">{tr("O painel testa cada suporte no PoB2, um por um. Leva alguns segundos, e as outras contas esperam enquanto isso.")}</p></>}
      </> },
      { id: "nivel", nome: tr("Subir de nível"), corpo: <>
        <p className="atr-conclusao">{tr("Do nível {0} para o {1}:", skill.nivel, skill.nivel + 1)} {skill.maximo ? tr("já está no nível máximo") : <><span className="sit-ok">{ganhoDaSkill(skill)}</span>{skill.pode ? tr(", pode subir agora") : tr(", pede nível {0}", skill.pede_nivel)}</>}.</p>
        {melhor === skill ? <p className="atr-conclusao"><span className="sit-ok">{tr("✓ É a que mais rende subir primeiro")}</span> {tr("entre as que já podem subir.")}</p>
          : melhor && <p className="atr-regra">{tr("Entre as que já podem subir, a que mais rende é {0}.", melhor.pt ?? melhor.nome)}</p>}
      </> },
      { id: "faz", nome: tr("O que faz"), corpo: <>
        <p className="atr-conclusao">{skill.descricao ?? tr("Sem descrição desta gema.")}</p>
        {skill.pt && skill.pt !== skill.nome && <p className="atr-regra">{tr("No jogo em inglês")}: {skill.nome}.</p>}
        <p className="atr-regra">{tr("O dano de cada skill é medido como se ela fosse a principal. Quantos encaixes livres a gema tem, o painel não sabe.")}</p>
      </> },
    ];
  } else if (card) {
    rotulo = <>{card.nome} · {tr("o que você tem e de onde vem")}</>;
    titulo = card.titulo;
    acoes = <button className="botao" onClick={verEquipamento}>{tr("Ver o equipamento")}</button>;
    abas = card.id === "atributos" ? [{ id: "placar", nome: tr("Tem e pedem"), corpo: <><TemEPedem painel={painel} motor={motor} />{praAtributos}</> }]
      : [
        ...(card.id === "golpe" ? [{ id: "tipos", nome: tr("Por tipo de dano"), corpo: <><PorTipoDeGolpe stats={b.stats} />{praAtributos}</> }] : []),
        { id: "pecas", nome: tr("De onde vem"), corpo: <><DeOndeVem painel={painel} motor={motor} card={card} />{praAtributos}</> },
      ];
  }
  const escolhida = abas.find((a) => a.id === aba) ?? abas[0];

  return (
    <section className="atributos personagem">
      <header className="atr-topo">
        <h1 className="titulo">{tr("Personagem")}</h1>
        <p className="sub">{tr("Clique num card para ver de onde vem. A skill com a faixa laranja mede o dano em todas as telas.")}</p>
      </header>
      <div className="sg-faixa">
        <div className="pg-cards" role="group" aria-label={tr("Medidas da build")}>
          {cards.map((c) => (
            <button key={c.id} aria-pressed={qual === "c" + c.id} style={{ "--cor": c.cor } as React.CSSProperties} onClick={() => abrir("c" + c.id)}>
              <span className="rotulo">{c.nome}</span><b>{c.valor}</b>
              {c.cheio !== undefined && <span className="trilho" aria-hidden="true"><i style={{ width: `${c.cheio}%` }} /></span>}
              <small className={c.situacao}>{c.nota}</small>
            </button>
          ))}
        </div>
        {maisForte && principal && maisForte !== principal && (principal.dano ?? 0) < (maisForte.dano ?? 0) * 0.5 && (
          <p className="aviso">{tr("Hoje o painel mede por")} <b>{principal.pt ?? principal.nome}</b>{tr(", que veio marcada na build.")} <b>{maisForte.pt ?? maisForte.nome}</b> {tr("dá")} {num(maisForte.dano!)} {tr("por segundo. Se é com ela que você mata, meça por ela.")}{" "}
            <button className="atr-ver" disabled={trocando} onClick={() => medirPor(maisForte.grupo)}>{trocando ? tr("Refazendo os números…") : tr("Medir por {0}", maisForte.pt ?? maisForte.nome)}</button></p>
        )}
        {erro && <p className="aviso" role="alert"><b>{tr("Não deu:")}</b> {erro}</p>}
      </div>

      <div className="atr-corpo sg-corpo pg-corpo">
        <div className="sg-lado">
          <div className="sg-lista" aria-busy={!dados}>
            <h3><span>{tr("Skills e suportes")}</span><span>{skills.length || ""}</span></h3>
            {!dados ? <div className="esqueleto" style={{ height: 260 }} aria-label={tr("Medindo cada gema no PoB2")} />
              : !dados.disponivel ? <p className="regra">{tr("Motor do PoB2 desligado:")} {dados.motivo}.</p>
              : skills.length === 0 ? <p className="regra">{tr("Nenhuma gema de skill ativa nesta build.")}</p>
              : skills.map((s) => {
                const sup = suportes(s.grupo), comDano = s.tem_dano && (s.dano ?? 0) > 0, nome = s.pt ?? s.nome;
                return (
                  <button key={s.grupo + s.nome} className={"pg-skill" + (s.principal ? " principal" : "")} aria-pressed={qual === chave(s)} title={nome} onClick={() => abrir(chave(s))}>
                    <Encaixe nome={nome} icone={s.icone} grande />
                    <b>{nome}</b>
                    <small>{melhor === s && <><span className="sit-ok">{tr("▲ suba primeiro")}</span> · </>}{tr("nível")} {s.nivel}{s.principal && tr(", mede o dano do painel")}</small>
                    <span className="encaixes" aria-label={tr("Suportes: {0}", sup.map((x) => x.pt ?? x.nome).join(", "))}>{sup.map((x, i) => <Encaixe key={i} nome={x.pt ?? x.nome} icone={x.icone} suporte />)}</span>
                    <span className="skill-dano">{comDano ? <>{num(s.dano!)}<small>{tr("por segundo")}</small></> : <small>{tr("sem dano medido")}</small>}</span>
                  </button>
                );
              })}
          </div>
          <div className="sg-lista fixa">
            <button className="sg-item" aria-pressed={qual === "campanha"} onClick={() => abrir("campanha")}>
              <span className="n" aria-hidden="true">⚑</span><b>{tr("Bônus da campanha")}</b><small>{tr("{0} de {1} marcados", pegas, recompensas.length)}</small>
            </button>
          </div>
        </div>

        {qual === "campanha" ? (
          <section className="atr-detalhe sg-solta"><div className="atr-solucoes pg-campanha"><BonusDaCampanha key={b.modificado} painel={painel} aoSalvar={aoMudar} /></div></section>
        ) : !escolhida ? <section className="atr-detalhe sg-solta" aria-busy="true"><div className="esqueleto" /></section> : (
          <section className="atr-detalhe" aria-live="polite">
            <div className="atr-veredito">
              <span className="rotulo">{rotulo}</span>
              <div className="sg-titulo">{figura}<h2>{titulo}</h2></div>
              <div className="sg-linha">
                <div className="atr-nums">{nums.map(([v, r, c]) => <div key={r}><strong className={c}>{v}</strong><span>{r}</span></div>)}</div>
                {acoes && <div className="acoes">{acoes}</div>}
              </div>
            </div>
            <div className="atr-abas" role="tablist">
              {abas.map((a) => <button key={a.id} role="tab" aria-selected={a.id === escolhida.id} onClick={() => setAba(a.id)}>{a.nome}</button>)}
            </div>
            <div className="atr-solucoes" key={qual + escolhida.id}>{escolhida.corpo}</div>
          </section>
        )}
      </div>
    </section>
  );
}

