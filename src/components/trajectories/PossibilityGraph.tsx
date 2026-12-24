"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { TransferEditor } from "./TransferEditor";
import { noEdits, recompute, type Draws } from "./recompute";
import { TwoRoundGraph, type GraphEvent } from "./TwoRoundGraph";
import { YearSwitch } from "./YearSwitch";
import { useEnsemble, useYear } from "./useYear";
import { candidateName, eventName, eventPublics, eventWording, isJudicial, visible, frDate, weekStart, type Ensemble, type Year } from "./ensemble-data";
import { Sheet } from "./Sheet";
import "./possibility-graph.css";

const points = (value: number) => `${value > 0 ? "+" : "−"}${Math.abs(value * 100).toLocaleString("fr-FR", { maximumFractionDigits: 2, minimumFractionDigits: 2 })} pt`;

const levels: Record<string, string> = { zero: "Sans effet : aucune réaction appliquée", ordinary: "Ordinaire", high: "Forte", extreme: "Exceptionnelle" };
const actorLabels: Record<string, string> = { endorsement: "Bénéficiaire", agreement_ratified: "Bénéficiaire", debate: "Participants", withdrawal: "Se retire" };

// Loaded only when the transfer editor is opened.
const drawFiles: Record<Year, () => Promise<{ default: unknown }>> = {
  2017: () => import("../../data/scenario-draws-2017.json"),
  2022: () => import("../../data/scenario-draws-2022.json"),
  2027: () => import("../../data/scenario-draws-2027.json"),
};

function SimulatedDetail({ ensemble, event }: { ensemble: Ensemble; event: Extract<GraphEvent, { kind: "simulated" }> }) {
  const person = (id: string) => candidateName(ensemble, id);
  const choice = (id: string) => id === "abstention" ? "Abstention" : person(id);
  const effects = Object.entries(event.effect ?? {}).filter(([, value]) => visible(value));
  const facts = [
    [actorLabels[event.type] ?? "Acteur", event.actors.map(person).join(", ")],
    ["Cible", event.targets.map(person).join(", ")],
    ["Ampleur (tirée au sort)", event.type === "withdrawal" ? "" : levels[event.intensity ?? ""]],
    ["Réception (tirée au sort)", event.reception && (event.reception === "unpopular" ? "Mal reçue" : "Bien reçue")],
    ["Jugé le plus convaincant (au sort)", event.strong && person(event.strong)],
    ["Jugé en difficulté (au sort)", event.weak && person(event.weak)],
  ].filter(([, value]) => value);
  const repeats = event.count ?? 1;
  const sentences = eventWording(ensemble, event);
  const publics = event.intensity === "zero" ? [] : eventPublics(ensemble, event);
  const ages = Object.entries(event.byAge ?? {}).filter(([, value]) => visible(value));
  const most = ages.reduce((best, row) => Math.abs(row[1]) > Math.abs(best[1]) ? row : best, ages[0]);
  const withdrawal = event.type === "withdrawal";
  return <>
    {facts.length > 0 && <dl className="event-facts">{facts.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>}
    {sentences.length > 0 && <>
      <h3>{ensemble.names ? "Phrase d’origine" : "Ce que les profils synthétiques ont lu"}</h3>
      {sentences.map(sentence => <blockquote key={sentence} className="event-wording">{sentence}</blockquote>)}
      {ensemble.names && <p className="sheet-note">Pour les élections passées, aucune réaction n’a été demandée à un modèle : l’effet vient d’une règle sans noms tirée de ces phrases.</p>}
    </>}
    {isJudicial(event) && <p className="sheet-note">Affaire inventée. Le modèle tire au sort le candidat concerné ; le site ne nomme personne.</p>}
    {publics.length > 0 && <>
      <h3>Publics concernés</h3>
      {publics.map(group => <div key={group.id ?? ""}>
        <p className="sheet-note">{publics.length > 1 && group.id && `${choice(group.id)} · `}{Math.round(group.share * 100)} % des profils :</p>
        <ul className="publics-list">{group.publics.map(name => <li key={name}>{name}</li>)}</ul>
      </div>)}
      <p className="sheet-note">Un modèle a choisi ces groupes ; chacun se définit uniquement par les critères écrits. Ces profils réagissent pleinement, les autres à {Math.round((ensemble.publics?.outsideReach ?? 1) * 100)} % (hypothèse).</p>
    </>}
    {effects.length > 0 && <>
      <h3>{withdrawal ? "Où vont ses voix (principaux gains)" : "Effet simulé sur les inscrits"}</h3>
      <ul className="effect-list">{effects.map(([id, value]) => <li key={id}><span>{choice(id)}</span><b className={value > 0 ? "is-up" : ""}>{points(value)}</b></li>)}</ul>
      {withdrawal && <p className="sheet-note"><Link href="/scenarios/methode#s5">Voir l’hypothèse de reports et sa source</Link></p>}
      {ages.length > 0 && <><h3>Réaction par âge · {choice(effects[0][0])}</h3>
        <dl className="effect-ages">{ages.map(([band, value]) => <div key={band} className={band === most[0] ? "is-most" : ""}><dt>{band} ans</dt><dd>{points(value)}</dd></div>)}</dl></>}
    </>}
    {repeats > 1 && <p className="sheet-note">Tiré {repeats} fois cette semaine ; l’effet montré est celui de la première occurrence.</p>}
  </>;
}

export function PossibilityGraph() {
  const [year, setYear] = useYear();
  const [path, setPath] = useState(0);
  const [activeDuel, setActiveDuel] = useState<string | null>(null);
  const [activeWinner, setActiveWinner] = useState<string | null>(null);
  const [selection, setSelection] = useState<GraphEvent | null>(null);
  const [edits, setEdits] = useState(noEdits);
  const [loaded, setLoaded] = useState<Partial<Record<Year, Draws>>>({});
  const draws = loaded[year] ?? null;
  const load = () => { if (!draws) drawFiles[year]().then(file => setLoaded(all => ({ ...all, [year]: file.default as unknown as Draws }))); };
  const base = useEnsemble(year);
  const ensemble = useMemo(() => base && draws && (edits.out.length || Object.keys(edits.rows).length) ? recompute(base, draws, edits) : base, [base, draws, edits]);
  const changeYear = (next: Year) => { setYear(next); setPath(0); setActiveDuel(null); setActiveWinner(null); setSelection(null); setEdits(noEdits); };
  const home = year === 2027 ? "/scenarios/" : `/scenarios/?annee=${year}`;

  if (!base || !ensemble) return <main id="contenu" className="possibility"><YearSwitch year={year} onChange={changeYear} /><p role="status">Chargement de {year}…</p></main>;

  return <main id="contenu" className="possibility">
    <header className="possibility-intro"><p className="possibility-kicker"><Link href={home}>← Résultats</Link></p><h1>Les trajectoires</h1></header>
    <YearSwitch year={year} onChange={changeYear}>
      <TransferEditor key={year} base={base} shown={ensemble} draws={draws} edits={edits} onOpen={load} onChange={setEdits} />
    </YearSwitch>
    <div className="possibility-legend"><span><i className="legend-line" /> Parcours enregistré</span><span><i className="legend-active" /> Parcours sélectionné</span><span><i className="legend-observed" /> Événement observé</span><span><i className="legend-diamond" /> Événement simulé</span></div>
    <nav className="rounds-navigation" aria-label="Accéder aux résultats"><a href="#premier-tour">Premier tour ↓</a><a href="#second-tour">Second tour ↓</a></nav>
    {(edits.out.length > 0 || Object.keys(edits.rows).length > 0) && <div className="edits-banner" role="status">
      <p><strong>Reports modifiés.</strong> {edits.out.length > 0 && `Sans ${edits.out.map(id => candidateName(base, id)).join(", ")}. `}Les chiffres sont recalculés ; les événements ne sont pas rejoués.</p>
      <button type="button" onClick={() => setEdits(noEdits)}>Revenir à l’origine</button>
    </div>}
    <TwoRoundGraph key={year} removed={edits.out} year={year} ensemble={ensemble} path={path} activeDuel={activeDuel} activeWinner={activeWinner} onEvent={setSelection} onChange={next => { setActiveDuel(next.duel); setActiveWinner(next.winner); if (next.path !== undefined) setPath(next.path); setSelection(null); }} />
    {selection && <Sheet className="event-sheet" label="Détail de l’événement" live onClose={() => setSelection(null)}><div className="sheet-header"><div><p className="possibility-kicker">{selection.kind === "observed" ? `Observé · ${frDate(selection.event.date, "short", true)}` : `Fictif · semaine du ${frDate(weekStart(ensemble, selection.week), "short", true)}`}</p><h2>{selection.kind === "observed" ? selection.event.title : eventName(selection.type)}</h2></div><button type="button" className="sheet-close" onClick={() => setSelection(null)} aria-label="Fermer le détail">×</button></div>{selection.kind === "observed" ? <>{selection.event.description && <p>{selection.event.description}</p>}{selection.event.url ? <a href={selection.event.url} target="_blank" rel="noreferrer">Lire la source ↗</a> : <p>Événement issu du jeu historique du projet.</p>}</> : <SimulatedDetail ensemble={ensemble} event={selection} />}</Sheet>}
  </main>;
}
