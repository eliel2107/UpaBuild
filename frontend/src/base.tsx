import { useState } from "react";
import { num } from "./formato";
import type { Item } from "./tipos";

export const RESISTENCIAS = [
  { stat: "FireResist", nome: "Fogo", cor: "var(--fogo)" },
  { stat: "ColdResist", nome: "Gelo", cor: "var(--gelo)" },
  { stat: "LightningResist", nome: "Raio", cor: "var(--raio)" },
  { stat: "ChaosResist", nome: "Caos", cor: "var(--caos)" },
];

export const GOLPES = [
  { stat: "PhysicalMaximumHitTaken", nome: "Físico", cor: "var(--texto-2)" },
  { stat: "FireMaximumHitTaken", nome: "Fogo", cor: "var(--fogo)" },
  { stat: "ColdMaximumHitTaken", nome: "Gelo", cor: "var(--gelo)" },
  { stat: "LightningMaximumHitTaken", nome: "Raio", cor: "var(--raio)" },
  { stat: "ChaosMaximumHitTaken", nome: "Caos", cor: "var(--caos)" },
];

// Medidas do motor do PoB2 mostradas no painel; em todas, maior é melhor.
export const MEDIDAS: { chave: string; nome: string; tipo?: "pct" | "vel" | "dec" }[] = [
  { chave: "CombinedDPS", nome: "Dano por segundo", tipo: "dec" },
  { chave: "Life", nome: "Vida" },
  { chave: "EnergyShield", nome: "Escudo de energia" },
  { chave: "FireResist", nome: "Res. fogo", tipo: "pct" },
  { chave: "ColdResist", nome: "Res. gelo", tipo: "pct" },
  { chave: "LightningResist", nome: "Res. raio", tipo: "pct" },
  { chave: "ChaosResist", nome: "Res. caos", tipo: "pct" },
  { chave: "Str", nome: "Força" },
  { chave: "Dex", nome: "Destreza" },
  { chave: "Int", nome: "Inteligência" },
  { chave: "Spirit", nome: "Espírito" },
  { chave: "Mana", nome: "Mana" },
  { chave: "Armour", nome: "Armadura" },
  { chave: "Evasion", nome: "Evasão" },
  { chave: "EffectiveMovementSpeedMod", nome: "Velocidade de movimento", tipo: "vel" },
  { chave: "TotalEHP", nome: "Vida efetiva" },
];

export function medida(v: number, tipo?: "pct" | "vel" | "dec", sinal = false): string {
  const n = tipo === "vel" ? v * 100 : v;
  const texto = tipo === "dec" && Math.abs(n) < 100
    ? n.toLocaleString("pt-BR", { maximumFractionDigits: 1 }).replace("-", "−")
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
  { stat: "Str", nome: "Força" },
  { stat: "Dex", nome: "Destreza" },
  { stat: "Int", nome: "Inteligência" },
];

export async function buscar<T>(url: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

export async function enviar<T>(url: string, corpo?: unknown): Promise<T> {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo ?? {}) });
  const d = await r.json();
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Não deu certo.");
  return d;
}

export const pct = (v: number) => v.toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + "%";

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

export const RARIDADE_NOME: Record<string, string> = { NORMAL: "Normal", MAGIC: "Mágico", RARE: "Raro", UNIQUE: "Único" };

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
  if (Math.abs(dano) < 0.05 && Math.abs(vida) < 0.05) return <span className="ganho sit-neutra">não muda dano nem vida efetiva</span>;
  return <>
    {Math.abs(dano) >= 0.05 && <span className={"ganho " + corDoGanho(dano)}>{pctComSinal(dano)} de dano</span>}
    {Math.abs(dano) >= 0.05 && Math.abs(vida) >= 0.05 && " "}
    {Math.abs(vida) >= 0.05 && <span className={"ganho " + corDoGanho(vida)}>{pctComSinal(vida)} de vida efetiva</span>}
  </>;
}

/** Nome do slot com o artigo, para caber no meio de uma frase. */
const NO_MEIO_DA_FRASE: Record<string, string> = {
  "Weapon 1": "a arma principal", "Weapon 2": "a mão secundária", Helmet: "o elmo", "Body Armour": "o peitoral", Gloves: "as luvas",
  Boots: "as botas", Belt: "o cinto", Amulet: "o amuleto", "Ring 1": "o anel 1", "Ring 2": "o anel 2",
};
export const comArtigo = (slot: string) => NO_MEIO_DA_FRASE[slot] ?? "a peça";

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
