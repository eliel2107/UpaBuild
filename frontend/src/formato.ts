const inteiro = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
const decimal = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });

export const num = (v: number) => inteiro.format(v).replace("-", "−");

export function preco(v: number): string {
  if (v >= 100) return inteiro.format(v);
  if (v >= 1) return decimal.format(v);
  return new Intl.NumberFormat("pt-BR", { maximumSignificantDigits: 2 }).format(v);
}

export function duracao(segundos: number): string {
  const h = Math.floor(segundos / 3600);
  const m = Math.floor((segundos % 3600) / 60);
  if (h) return `${h} h ${String(m).padStart(2, "0")} min`;
  if (m) return `${m} min`;
  return `${segundos} s`;
}

export function hora(iso: string | null): string {
  if (!iso) return "sem dado";
  return new Date(iso).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
}

export function dataHora(iso: string | null): string {
  if (!iso) return "sem dado";
  return new Date(iso).toLocaleString("pt-BR", {
    day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit",
  });
}

const CLASSES: Record<string, string> = {
  Duelist: "Duelista", Sorceress: "Feiticeira", Druid: "Druida", Warrior: "Guerreiro",
  Ranger: "Patrulheira", Huntress: "Caçadora", Mercenary: "Mercenário", Monk: "Monge",
  Witch: "Bruxa", Shadow: "Sombra", "Master-at-Arms": "Mestre de Armas", "Master at Arms": "Mestre de Armas", Knight: "Cavaleiro",
};
export const classe = (c: string | null) => (c ? CLASSES[c] ?? c : "");
