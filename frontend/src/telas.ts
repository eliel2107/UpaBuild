import { TELAS_EXTRAS } from "./extras";

export type Tela = "agora" | "seguir" | "avaliar" | "arvore" | "equipamento" | "personagem" | "sessao" | `extra-${string}`;

export const TELAS: { id: Tela; nome: string }[] = [
  { id: "agora", nome: "Agora" },
  { id: "seguir", nome: "Seguir build" },
  { id: "avaliar", nome: "Avaliar" },
  { id: "arvore", nome: "Árvore" },
  { id: "equipamento", nome: "Equipamento" },
  { id: "personagem", nome: "Personagem" },
  { id: "sessao", nome: "Sessão" },
];
for (const t of TELAS_EXTRAS) TELAS.splice(TELAS.findIndex((x) => x.id === t.depoisDe) + 1, 0, { id: t.id, nome: t.nome });

export const telaDoEndereco = (): Tela => {
  const h = location.hash.slice(1) as Tela;
  return TELAS.some((t) => t.id === h) ? h : "agora";
};
