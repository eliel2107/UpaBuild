import { TELAS_EXTRAS } from "./extras";
import { tr } from "./idioma";

export type Tela = "agora" | "seguir" | "avaliar" | "atributos" | "arvore" | "equipamento" | "personagem" | "sessao" | `extra-${string}`;

export const TELAS: { id: Tela; nome: string }[] = [
  { id: "agora", nome: tr("Início") },
  { id: "seguir", nome: tr("Seguir build") },
  { id: "avaliar", nome: tr("Avaliar") },
  { id: "atributos", nome: tr("Atributos") },
  { id: "arvore", nome: tr("Árvore") },
  { id: "equipamento", nome: tr("Equipamento") },
  { id: "personagem", nome: tr("Personagem") },
  { id: "sessao", nome: tr("Sessão") },
];
for (const t of TELAS_EXTRAS) TELAS.splice(TELAS.findIndex((x) => x.id === t.depoisDe) + 1, 0, { id: t.id, nome: t.nome });

export const telaDoEndereco = (): Tela => {
  const h = location.hash.slice(1) as Tela;
  return TELAS.some((t) => t.id === h) ? h : "agora";
};
