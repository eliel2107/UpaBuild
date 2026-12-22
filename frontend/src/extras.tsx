import type { ComponentType } from "react";
import { TelaCriar } from "./Criar";
import { Evolucao } from "./Evolucao";
import { tr } from "./idioma";
import "./criar.css";

/** Tela que entra no menu depois de outra. `cheio` tira a rolagem, para a árvore ocupar tudo. */
export interface TelaExtra {
  id: `extra-${string}`; nome: string; depoisDe: string;
  Tela: ComponentType<{ cheio: (sim: boolean) => void }>;
}

export const TELAS_EXTRAS: TelaExtra[] = [{ id: "extra-criar", nome: tr("Criar build"), depoisDe: "seguir", Tela: TelaCriar }];
/** A evolução por ato na tela Seguir build. Com `etapa`, vai em abas dentro do detalhe, contra essa etapa do guia. */
export const NoSeguir: ComponentType<{ build: string; versao: string; etapa: number | null }> | null = ({ build, versao, etapa }) => (etapa !== null
  ? <Evolucao origem={{ build }} versao={versao} etapaDoGuia={etapa} />
  : (
    <section aria-label={tr("Evolução por ato")}>
      <h2 className="ev-titulo">{tr("Evolução por ato")}</h2>
      <p className="sub" style={{ marginBottom: 16 }}>{tr("O que mudou de um ato para o outro e quanto cada troca rendeu.")}</p>
      <Evolucao origem={{ build }} versao={versao} />
    </section>
  ));
