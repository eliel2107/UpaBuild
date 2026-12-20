import type { ComponentType } from "react";

/** Tela que entra no menu sem fazer parte do aplicativo publicado. `cheio` tira a rolagem, para a árvore ocupar tudo. */
export interface TelaExtra {
  id: `extra-${string}`; nome: string; depoisDe: string;
  Tela: ComponentType<{ cheio: (sim: boolean) => void }>;
}

/** Vazio no aplicativo. Uma compilação de teste troca este arquivo por outro com as telas dela. */
export const TELAS_EXTRAS: TelaExtra[] = [];
/** Bloco a mais no fim da tela Seguir build. */
export const NoSeguir: ComponentType<{ build: string; versao: string }> | null = null;
