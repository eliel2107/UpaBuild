export interface Problema {
  id: string;
  gravidade: "critico" | "atencao" | "info";
  titulo: string;
  detalhe: string;
  regra: string;
}

export interface ModAvaliado {
  texto: string;
  tier: number | null;
  total_tiers: number | null;
  tipo: string | null;
  qualidade: number | null;
}

export interface Item {
  raridade: string;
  nome: string;
  base: string;
  nome_pt?: string;
  base_pt?: string;
  nivel_item: number | null;
  implicitos: string[];
  mods: string[];
}

export interface Filtro {
  rotulo: string;
  minimo: number;
  id_trade: string;
  motivo: string;
}

export interface Slot {
  slot: string;
  rotulo: string;
  item: Item | null;
  nota: number | null;
  motivo: string;
  mods: ModAvaliado[];
  afixos_livres: number | null;
  mais_fraco: boolean;
  busca: { url: string | null; filtros: Filtro[]; nivel_maximo: number; observacao: string | null };
}

export interface Visita {
  area_id: string;
  nome: string;
  nome_conhecido: boolean;
  nivel_area: number;
  inicio: string;
  cidade: boolean;
  segundos: number;
}

export interface Log {
  encontrado: boolean;
  caminho: string;
  personagem: { nome: string; classe: string; nivel: number } | null;
  escrito_em: string | null;
  sessao: {
    inicio: string | null;
    ultima_linha: string | null;
    segundos: number;
    encerrada: boolean;
    mortes: number;
    niveis_ganhos: number;
    area_atual: Visita | null;
    visitas: Visita[];
    total_visitas: number;
  };
}

export interface Recompensa {
  id: string;
  ato: number;  // 7 = depois da campanha
  area: string;
  nivel: number;
  como: string;
  opcoes: { texto: string; res: Record<string, number> }[];
  marcada: number | null;
  ao_alcance: boolean;
}

export interface Campanha { editavel: boolean; recompensas: Recompensa[] }

export interface Painel {
  build: {
    arquivo: string;
    classe: string;
    ascensao: string | null;
    nivel: number;
    modificado: string;
    criterio: string;
    skill_principal: string | null;
    stats: Record<string, number>;
    skills: { principal: boolean; gemas: { nome: string; pt?: string; icone?: string | null; nivel: number; suporte: boolean }[] }[];
  } | null;
  pasta_builds?: string;
  avisos: string[];
  problemas: Problema[];
  campanha: Campanha;
  slots: Slot[];
  sets_de_armas?: { set: number; pecas: { slot: string; rotulo: string; item: Item | null }[] }[];
  cap_resistencia: number;
  liga: string;
  log: Log;
}

export interface BuildListada {
  arquivo: string;
  modificado: string;
  classe: string;
  ascensao: string | null;
  nivel: number;
}

export interface Economia {
  liga: string;
  moedas: { id: string; nome: string; imagem: string | null; em_exalted: number; em_divine: number; variacao_7d: number | null }[];
  exalted_por_divine: number | null;
  atualizado_em: string | null;
  erro: string | null;
}

export interface ItemAVender { id: string; nome: string; base: string; raridade: string; titulo: string; preco: number; origem: "poe.ninja" | "voce" }
export interface Venda { itens: ItemAVender[]; total: number; exalted_por_divine: number | null }
