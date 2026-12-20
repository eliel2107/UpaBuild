import { useState } from "react";
import { num } from "./formato";
import type { Item } from "./tipos";
import { LOCAL, tr } from "./idioma";

export const RESISTENCIAS = [
  { stat: "FireResist", nome: tr("Fogo"), cor: "var(--fogo)" },
  { stat: "ColdResist", nome: tr("Gelo"), cor: "var(--gelo)" },
  { stat: "LightningResist", nome: tr("Raio"), cor: "var(--raio)" },
  { stat: "ChaosResist", nome: tr("Caos"), cor: "var(--caos)" },
];

export const GOLPES = [
  { stat: "PhysicalMaximumHitTaken", nome: tr("Físico"), cor: "var(--texto-2)" },
  { stat: "FireMaximumHitTaken", nome: tr("Fogo"), cor: "var(--fogo)" },
  { stat: "ColdMaximumHitTaken", nome: tr("Gelo"), cor: "var(--gelo)" },
  { stat: "LightningMaximumHitTaken", nome: tr("Raio"), cor: "var(--raio)" },
  { stat: "ChaosMaximumHitTaken", nome: tr("Caos"), cor: "var(--caos)" },
];

// Medidas do motor do PoB2 mostradas no painel; em todas, maior é melhor.
export const MEDIDAS: { chave: string; nome: string; tipo?: "pct" | "vel" | "dec" }[] = [
  { chave: "CombinedDPS", nome: tr("Dano por segundo"), tipo: "dec" },
  { chave: "Life", nome: tr("Vida") },
  { chave: "EnergyShield", nome: tr("Escudo de energia") },
  { chave: "FireResist", nome: tr("Res. fogo"), tipo: "pct" },
  { chave: "ColdResist", nome: tr("Res. gelo"), tipo: "pct" },
  { chave: "LightningResist", nome: tr("Res. raio"), tipo: "pct" },
  { chave: "ChaosResist", nome: tr("Res. caos"), tipo: "pct" },
  { chave: "Str", nome: tr("Força") },
  { chave: "Dex", nome: tr("Destreza") },
  { chave: "Int", nome: tr("Inteligência") },
  { chave: "Spirit", nome: tr("Espírito") },
  { chave: "Mana", nome: "Mana" },
  { chave: "Armour", nome: tr("Armadura") },
  { chave: "Evasion", nome: tr("Evasão") },
  { chave: "EffectiveMovementSpeedMod", nome: tr("Velocidade de movimento"), tipo: "vel" },
  { chave: "TotalEHP", nome: tr("Vida efetiva") },
];

export function medida(v: number, tipo?: "pct" | "vel" | "dec", sinal = false): string {
  const n = tipo === "vel" ? v * 100 : v;
  const texto = tipo === "dec" && Math.abs(n) < 100
    ? n.toLocaleString(LOCAL, { maximumFractionDigits: 1 }).replace("-", "−")
    : num(n);
  return (sinal && n > 0 ? "+" : "") + texto + (tipo === "pct" || tipo === "vel" ? "%" : "");
}

export interface Motor {
  disponivel: boolean;
  motivo?: string;
  build?: string;
  base?: Record<string, number>;
  valor?: Record<string, Record<string, number>>;
}

export const ATRIBUTOS = [
  { stat: "Str", nome: tr("Força") },
  { stat: "Dex", nome: tr("Destreza") },
  { stat: "Int", nome: tr("Inteligência") },
];

export async function buscar<T>(url: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

export async function enviar<T>(url: string, corpo?: unknown): Promise<T> {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo ?? {}) });
  const d = await r.json();
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : tr("Não deu certo."));
  return d;
}

export const pct = (v: number) => v.toLocaleString(LOCAL, { maximumFractionDigits: 1 }) + "%";

/** Link de busca do trade (ou da página do PoB2): abre no navegador padrão do computador (o painel roda em janela de app, sem abas). */
export function LinkTrade({ href, className, children }: { href: string; className?: string; children: React.ReactNode }) {
  const abrir = async (e: React.MouseEvent) => {
    e.preventDefault();
    try {
      const r = await fetch("/api/abrir", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: href }) });
      if (!r.ok || !(await r.json()).aberto) throw new Error();
    } catch { window.open(href, "_blank", "noopener"); }  // se o painel não conseguir, abre por aqui mesmo
  };
  return <a className={className} href={href} target="_blank" rel="noopener noreferrer" onClick={abrir}>{children}</a>;
}

export const RARIDADE: Record<string, string> = { NORMAL: "normal", MAGIC: "magico", RARE: "raro", UNIQUE: "unico" };

export const RARIDADE_NOME: Record<string, string> = { NORMAL: "Normal", MAGIC: tr("Mágico"), RARE: tr("Raro"), UNIQUE: tr("Único") };

export const PAGINA_DO_PROJETO = "https://github.com/eliel2107/UpaBuild";

export const PAGINA_DO_POB = "https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest";

/** Gema desenhada como encaixe do jogo: imagem redonda; sem imagem, as iniciais. */
export function Encaixe({ nome, icone, grande, suporte }: { nome: string; icone?: string | null; grande?: boolean; suporte?: boolean }) {
  const [falhou, setFalhou] = useState(false);
  return (
    <span className={"encaixe" + (grande ? " grande" : "") + (suporte ? " suporte" : "")} title={nome}>
      {icone && !falhou
        ? <img src={icone} alt="" loading="lazy" onError={() => setFalhou(true)} />
        : <span aria-hidden="true">{nome.split(/\s+/).slice(0, 2).map((p) => p[0]).join("").toUpperCase()}</span>}
    </span>
  );
}

/** "+4,2%" ou "−1,0%". */
export const pctComSinal = (v: number) => (v > 0 ? "+" : v < 0 ? "−" : "") + pct(Math.abs(v));
export const corDoGanho = (v: number) => (v > 0.04 ? "sit-ok" : v < -0.04 ? "sit-erro" : "sit-neutra");

/** Dano e vida efetiva lado a lado, só o que muda. */
export function Ganho({ dano, vida }: { dano: number; vida: number }) {
  if (Math.abs(dano) < 0.05 && Math.abs(vida) < 0.05) return <span className="ganho sit-neutra">{tr("não muda dano nem vida efetiva")}</span>;
  return <>
    {Math.abs(dano) >= 0.05 && <span className={"ganho " + corDoGanho(dano)}>{pctComSinal(dano)} {tr("de dano")}</span>}
    {Math.abs(dano) >= 0.05 && Math.abs(vida) >= 0.05 && " "}
    {Math.abs(vida) >= 0.05 && <span className={"ganho " + corDoGanho(vida)}>{pctComSinal(vida)} {tr("de vida efetiva")}</span>}
  </>;
}

/** Nome do slot com o artigo, para caber no meio de uma frase. */
const NO_MEIO_DA_FRASE: Record<string, string> = {
  "Weapon 1": tr("a arma principal"), "Weapon 2": tr("a mão secundária"), Helmet: tr("o elmo"), "Body Armour": tr("o peitoral"), Gloves: tr("as luvas"),
  Boots: tr("as botas"), Belt: tr("o cinto"), Amulet: tr("o amuleto"), "Ring 1": tr("o anel 1"), "Ring 2": tr("o anel 2"),
};
export const comArtigo = (slot: string) => NO_MEIO_DA_FRASE[slot] ?? tr("a peça");
/** "do elmo", "da arma principal": o slot depois de "de", que cada idioma escreve do seu jeito. */
const DEPOIS_DE: Record<string, string> = {
  "Weapon 1": tr("da arma principal"), "Weapon 2": tr("da mão secundária"), Helmet: tr("do elmo"), "Body Armour": tr("do peitoral"), Gloves: tr("das luvas"),
  Boots: tr("das botas"), Belt: tr("do cinto"), Amulet: tr("do amuleto"), "Ring 1": tr("do anel 1"), "Ring 2": tr("do anel 2"),
};
export const depoisDe = (slot: string) => DEPOIS_DE[slot] ?? tr("da peça");

export const nomeDoItem = (i: Item) => i.nome_pt ?? (i.nome === i.base ? i.base_pt ?? i.nome : i.nome);

/** Imagem de uma peça da build; some quando não há arte para ela. */
export function ArteDaPeca({ build, versao, slot, alternativa }: { build: string; versao: string; slot: string; alternativa?: React.ReactNode }) {
  const src = `/api/icone?build=${encodeURIComponent(build)}&slot=${encodeURIComponent(slot)}&v=${versao}`;
  return <Arte key={src} src={src} alternativa={alternativa} />;
}
export function Arte({ src, alternativa }: { src: string; alternativa?: React.ReactNode }) {
  const [falhou, setFalhou] = useState(false);
  return falhou ? <>{alternativa ?? null}</> : <img src={src} alt="" loading="lazy" onError={() => setFalhou(true)} />;
}
