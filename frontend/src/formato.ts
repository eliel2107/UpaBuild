import { LOCAL, tr } from "./idioma";
const inteiro = new Intl.NumberFormat(LOCAL, { maximumFractionDigits: 0 });
const decimal = new Intl.NumberFormat(LOCAL, { maximumFractionDigits: 2 });

export const num = (v: number) => inteiro.format(v).replace("-", "−");

export function preco(v: number): string {
  if (v >= 100) return inteiro.format(v);
  if (v >= 1) return decimal.format(v);
  return new Intl.NumberFormat(LOCAL, { maximumSignificantDigits: 2 }).format(v);
}

export function duracao(segundos: number): string {
  const h = Math.floor(segundos / 3600);
  const m = Math.floor((segundos % 3600) / 60);
  if (h) return tr("{0} h {1} min", h, String(m).padStart(2, "0"));
  if (m) return `${m} min`;
  return `${segundos} s`;
}

export function hora(iso: string | null): string {
  if (!iso) return tr("sem dado");
  return new Date(iso).toLocaleTimeString(LOCAL, { hour: "2-digit", minute: "2-digit" });
}

export function dataHora(iso: string | null): string {
  if (!iso) return tr("sem dado");
  return new Date(iso).toLocaleString(LOCAL, {
    day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit",
  });
}

const CLASSES: Record<string, string> = {
  Duelist: tr("Duelista"), Sorceress: tr("Feiticeira"), Druid: tr("Druida"), Warrior: tr("Guerreiro"),
  Ranger: tr("Patrulheira"), Huntress: tr("Caçadora"), Mercenary: tr("Mercenário"), Monk: tr("Monge"),
  Witch: tr("Bruxa"), Shadow: tr("Sombra"), "Master-at-Arms": tr("Mestre de Armas"), "Master at Arms": tr("Mestre de Armas"), Knight: tr("Cavaleiro"),
};
export const classe = (c: string | null) => (c ? CLASSES[c] ?? c : "");
