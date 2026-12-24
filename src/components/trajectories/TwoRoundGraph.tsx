"use client";

import { Fragment, useEffect, useRef, useState } from "react";
import { Sheet } from "./Sheet";
import { chartEvents } from "../../data/chartData";
import history from "../../data/scenario-history.json";
import { addDays, anchorId, candidateName, candidateShort, duelKey, eventName, frDate, groupEvents, strongestEvents, visible, weekStart, type Ensemble, type EnsemblePath, type Year } from "./ensemble-data";

type ObservedEvent = { date: string; title: string; description?: string; url?: string | null };
export type GraphEvent = { kind: "observed"; event: ObservedEvent } | { kind: "simulated"; week: number; type: string; intensity?: string; actors: string[]; targets: string[]; count?: number; effect?: Record<string, number>; byAge?: Record<string, number>; strong?: string; weak?: string; reception?: "popular" | "unpopular" };
type Props = {
  year: Year; ensemble: Ensemble; path: number; activeDuel: string | null; activeWinner: string | null;
  onChange: (selection: { path?: number; duel: string | null; winner: string | null }) => void;
  onEvent: (event: GraphEvent) => void;
  /** Candidates the reader pulled out: events that only concern them are shown as void. */
  removed: string[];
};
const pct = (n: number) => `${(n + 1e-10).toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} %`;
const count = (n: number) => n.toLocaleString("fr-FR");
const points = (share: number) => `${Math.abs(share * 100).toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} pt`;
const curve = (points: [number, number][]) => points.map(([x, y], i) => i ? `C ${points[i - 1][0]} ${(points[i - 1][1] + y) / 2}, ${x} ${(points[i - 1][1] + y) / 2}, ${x} ${y}` : `M ${x} ${y}`).join(" ");
const pastIds = ["google-10077", "retained-teddy-riner-2026-11-09", "google-129566"];
/** The last observed events before the simulation starts. */
function pastEvents(year: Year, start: string): (ObservedEvent & { id: string; label: string })[] {
  const day = (date: string) => frDate(date);
  if (year !== 2027) {
    const events: ObservedEvent[] = year === 2017 ? history.events2017 : history.events2022;
    return events.filter(event => event.date < start).slice(-3).map((event, i) => ({ ...event, id: `${year}-${i}`, label: day(event.date) }));
  }
  return pastIds.flatMap(id => chartEvents.filter(event => event.id === id)).map(event => ({
    id: event.id, label: event.shortDate, date: event.isoDate, title: event.id === "retained-teddy-riner-2026-11-09" ? event.summary : event.title,
    description: event.summaryKind === "source" ? event.summary : undefined, url: event.sourceUrl,
  }));
}
const topColumns = <T,>(all: T[], wanted: (T | undefined)[], limit: number, key: (value: T) => string) => {
  const pinned = [...new Map(wanted.filter(item => item !== undefined).map(item => [key(item), item])).values()];
  const rest = all.filter(item => !pinned.some(kept => key(kept) === key(item))).slice(0, Math.max(0, limit - pinned.length));
  return all.filter(item => [...pinned, ...rest].some(kept => key(kept) === key(item)));
};
const matches = (sample: EnsemblePath, duel: string | null, winner: string | null) =>
  (!duel || duelKey(sample.runoff.finalists) === duel) && (!winner || sample.runoff.winner === winner);

export function TwoRoundGraph({ year, ensemble, path, activeDuel, activeWinner, onChange, onEvent, removed }: Props) {
  const [detail, setDetail] = useState<"duel" | "winner" | null>(null);
  const [shock, setShock] = useState<string | null>(null);
  const [selectionKind, setSelectionKind] = useState<"duel" | "winner" | null>(null);
  const [showAll, setShowAll] = useState<"duels" | "winners" | null>(null);
  const [sort, setSort] = useState<{ column: "held" | "won"; up: boolean }>({ column: "held", up: false });
  const [narrow, setNarrow] = useState(false);
  const [picked, setPicked] = useState(false);
  const observed = ensemble.observed;
  const roundDates = ensemble.runoffAssumptions.secondRoundDates;
  const name = (id: string) => candidateName(ensemble, id);
  const short = (id: string) => candidateShort(ensemble, id);
  const who = (ids: string[]) => ids.length > 3 ? `${ids.length} candidats` : ids.map(name).join(", ");
  const weekDate = (week: number) => frDate(weekStart(ensemble, week));
  const gapDays = (Date.parse(roundDates.second) - Date.parse(roundDates.first)) / 864e5;
  // Between-round shocks sit at even steps (same fraction as their row on the canvas); dates are indicative.
  const shockDate = (i: number) => frDate(addDays(roundDates.first, Math.round(gapDays * (i + 1) / 4)));
  const anchor = anchorId(ensemble);
  const past = pastEvents(year, ensemble.provenance.start);
  useEffect(() => {
    const query = window.matchMedia("(max-width: 700px)");
    const update = () => setNarrow(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  useEffect(() => {
    if (!activeDuel && !activeWinner) { setDetail(null); setSelectionKind(null); }
  }, [activeDuel, activeWinner]);
  const example = ensemble.paths[path];
  const isVoid = (event: { actors: string[] }) => event.actors.length > 0 && event.actors.every(id => removed.includes(id));
  const total = ensemble.provenance.paths;
  const selectedDuel = ensemble.duels.find(duel => duel.key === activeDuel);
  const selectedWinner = ensemble.winners.find(winner => winner.candidate === activeWinner);
  const observedDuel = observed && ensemble.duels.find(duel => duel.key === duelKey(observed.finalists));
  const columns = narrow ? 3 : 5;
  const visibleDuels = topColumns(ensemble.duels, [selectedDuel, observedDuel], columns, duel => duel.key);
  const pinnedWinners = [...new Set([...(selectedDuel?.candidates ?? []), ...(selectedWinner ? [selectedWinner.candidate] : []), ...(observed ? [observed.winner] : [])])].map(id => ensemble.winners.find(winner => winner.candidate === id) ?? {candidate:id, count:0});
  const visibleWinners = [...ensemble.winners.filter(winner => !pinnedWinners.some(pinned => pinned.candidate === winner.candidate)).slice(0, Math.max(0, columns - pinnedWinners.length)), ...pinnedWinners].sort((a,b) => b.count-a.count || a.candidate.localeCompare(b.candidate));
  const duelRemainder = ensemble.duels.filter(duel => !visibleDuels.includes(duel));
  const winnerRemainder = ensemble.winners.filter(winner => !visibleWinners.includes(winner));
  const duelSlots = visibleDuels.length + Number(duelRemainder.length > 0);
  const winnerSlots = visibleWinners.length + Number(winnerRemainder.length > 0);
  // Phones drop the date gutter so each outcome column is wide enough for a candidate name (viewBox units, 1000 = full width).
  const left = narrow ? 30 : 215;
  const span = 960 - left;
  const center = (i: number, n: number) => left + span * (i + .5) / n;
  const weekCount = example.weeks.length;
  const rows = groupEvents(example.events);
  const half = (weekCount - 1) / 2;
  const duelX = (key: string) => center(Math.max(0, visibleDuels.findIndex(duel => duel.key === key) < 0 ? visibleDuels.length : visibleDuels.findIndex(duel => duel.key === key)), duelSlots);
  const winnerX = (key: string) => center(Math.max(0, visibleWinners.findIndex(winner => winner.candidate === key) < 0 ? visibleWinners.length : visibleWinners.findIndex(winner => winner.candidate === key)), winnerSlots);
  const weekHeights = Array.from({ length: weekCount },(_, week) => Math.max(100, rows.filter(event => event.week === week).length * 34 + 36));
  const offset = (week: number) => weekHeights.slice(0, week).reduce((sum, height) => sum + height, 0);
  const nowY = past.length * 58 + 100;
  const firstY = nowY + weekHeights.reduce((sum, height) => sum + height, 0) + 35;
  const interY = firstY + 165;
  const secondY = interY + 390;
  const height = secondY + 165;
  const maxShare = Math.max(.32, Math.ceil(Math.max(...ensemble.paths.flatMap(run => run.weeks.map(week => week.shares[anchor]))) * 10) / 10);
  const shareX = (value: number) => left + Math.max(0, Math.min(1, value / maxShare)) * span;
  const columnsBox = { left: `${left / 10}%`, width: `${span / 10}%` };
  const selected = Boolean(activeDuel || activeWinner || picked);
  function selectDuel(key: string) {
    const index = ensemble.paths.findIndex(sample => duelKey(sample.runoff.finalists) === key);
    onChange({ duel: key, winner: null, ...(index >= 0 ? {path: index} : {}) });
    setSelectionKind("duel"); setDetail("duel"); setShowAll(null); setShock(null); setPicked(false);
  }
  function selectWinner(id: string) {
    const duel = selectedDuel?.key ?? null;
    const index = ensemble.paths.findIndex(sample => sample.runoff.winner === id && (!duel || duelKey(sample.runoff.finalists) === duel));
    onChange({ duel, winner: id, ...(index >= 0 ? {path: index} : {}) });
    setSelectionKind("winner"); setDetail("winner"); setShowAll(null); setShock(null); setPicked(false);
  }
  function pickPath(index: number) { onChange({duel: null, winner: null, path: index}); setPicked(true); setSelectionKind(null); setDetail(null); setShock(null); setShowAll(null); }
  function clearSelection() { onChange({duel: null, winner: null, path: 0}); setSelectionKind(null); setDetail(null); setShock(null); setShowAll(null); setPicked(false); }
  const clearRef = useRef(clearSelection);
  clearRef.current = clearSelection;
  useEffect(() => {
    const keep = "button, a, select, summary, dialog, .event-sheet, .route-sheet, .choice-sheet, .selection-pill, .path-hit";
    const click = (event: MouseEvent) => { if (!(event.target as Element).closest(keep)) clearRef.current(); };
    const key = (event: KeyboardEvent) => { if (event.key === "Escape" && !(event.target as Element).closest("dialog")) clearRef.current(); };
    document.addEventListener("click", click);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("click", click); document.removeEventListener("keydown", key); };
  }, []);
  function openEvent(event: GraphEvent) { setDetail(null); setShock(null); onEvent(event); }
  const showDuel = selectedDuel ?? ensemble.duels.find(duel => duel.key === duelKey(example.runoff.finalists));
  const showWinner = selectedWinner ?? ensemble.winners.find(winner => winner.candidate === example.runoff.winner);
  const baseline = ensemble.baselineShares;
  const exampleTop = example.runoff.finalists.map(id => [id, example.firstRound[id] ?? 0] as const);
  const topEvents = strongestEvents(example, showDuel?.candidates ?? []).map(({ event, key }) => ({
    key, week: event.week,
    label: `${eventName(event.type)}${event.actors.length === 1 ? ` · ${name(event.actors[0])}` : ""}`,
    impact: showDuel!.candidates.filter(id => visible(event.effect?.[id] ?? 0)).map(id => `${short(id)} ${event.effect![id] > 0 ? "+" : "−"}${points(event.effect![id])}`),
  }));
  const beforePoints = (sample: EnsemblePath): [number, number][] => {
    const dx = duelX(duelKey(sample.runoff.finalists));
    const points: [number, number][] = [[shareX(baseline[anchor]), nowY]];
    sample.weeks.forEach(week => { const t = Math.max(0, (week.week - half) / half); points.push([shareX(week.shares[anchor]) * (1 - t) + dx * t, nowY + offset(week.week) + weekHeights[week.week] - 12]); });
    points.push([dx, firstY]);
    return points;
  };

  return <section className="continuous-stage" aria-label="Graphe des scénarios jusqu’au second tour">
    <div className="continuous-canvas" style={{height}}>
      <svg className="continuous-svg" viewBox={`0 0 1000 ${height}`} preserveAspectRatio="none" aria-hidden="true"><defs><pattern id="continuous-hatch" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="9" stroke="var(--rule)" strokeWidth="1" /></pattern></defs><rect x={left - 20} y={nowY} width={985 - left} height={secondY-nowY} fill="url(#continuous-hatch)" opacity=".26" />
        <path className="past-spine" d={`M ${shareX(baseline[anchor])} 20 L ${shareX(baseline[anchor])} ${nowY}`} />
        {ensemble.paths.map((sample, index) => {
          const dx = duelX(duelKey(sample.runoff.finalists));
          const wx = winnerX(sample.runoff.winner);
          const match = picked ? sample.seed === example.seed : matches(sample, activeDuel, activeWinner);
          const cls = `continuous-path ${selected ? (match ? "is-match" : "is-dim") : ""} ${sample.seed === example.seed ? "is-example" : ""}`;
          const before = beforePoints(sample);
          let shift = 0;
          const after: [number, number][] = [[dx, interY]];
          sample.runoff.shocks.forEach((shock, i) => { shift += shock.logOddsShift; const t = (i + 1) / 4; after.push([dx * (1-t) + wx*t + Math.max(-35, Math.min(35, shift*35)), interY + t*(secondY-interY)]); });
          after.push([wx,secondY]);
          return <g key={sample.seed}><path d={`${curve(before)} L ${dx} ${interY} ${curve(after).replace("M", "L")}`} className="path-hit" onClick={() => pickPath(index)}><title>{`${sample.runoff.finalists.map(short).join(" – ")}, ${short(sample.runoff.winner)} élu`}</title></path><path d={curve(before)} className={cls}/><path d={`M ${dx} ${firstY} L ${dx} ${interY}`} className={cls}/><path d={curve(after)} className={cls}/></g>;
        })}
        <path d={curve(beforePoints(example))} className="continuous-path is-example" />
        {example.weeks.filter(week => example.events.some(event => event.week === week.week)).map(week => { const point = beforePoints(example)[week.week + 1]; return point ? <rect key={week.week} x={point[0]-4} y={point[1]-4} width="8" height="8" className="example-marker" /> : null; })}
      </svg>
      {past.length > 0 && <p className="past-caption">FAITS OBSERVÉS</p>}
      {past.map((event,i) => <button key={event.id} type="button" className="continuous-event observed" style={{top: 45+i*58}} onClick={() => openEvent({kind:"observed", event})}><span className="event-date">{event.label}</span><span className="event-symbol"/><span className="event-title"><span className="sr-only">Observé : </span>{event.title}</span></button>)}
      <div className="continuous-rule" style={{top: nowY}}><span>POINT DE DÉPART · {frDate(ensemble.provenance.start, "short", true).toUpperCase()}</span><small>observé au-dessus · simulé en dessous</small></div>
      {Array.from({length:weekCount},(_,week) => { const events = rows.filter(event => event.week === week); return events.map((event,i) => <button key={`${week}-${i}`} type="button" className={`continuous-event simulated ${isVoid(event) ? "is-void" : ""}`} style={{top: nowY + offset(week) + 28 + i * 34}} onClick={() => openEvent({kind:"simulated", ...event})}><span className="event-date">{i === 0 ? weekDate(week) : ""}</span><span className="event-symbol"/><span className="event-title"><span className="sr-only">{isVoid(event) ? "Fictif, candidat retiré : " : "Fictif : "}</span>{eventName(event.type)}{event.count > 1 && <span className="event-count">×{event.count}</span>}{event.actors.length > 0 && <small> · {who(event.actors)}</small>}</span></button>); })}
      <div id="premier-tour" className="continuous-rule" style={{top:firstY}}><span>PREMIER TOUR · {frDate(roundDates.first, "long", true).toUpperCase()}</span><small>duels simulés · fréquence sur {count(total)} tirages</small></div>
      <div className="outcome-columns" style={{top:firstY+15, ...columnsBox, gridTemplateColumns:`repeat(${duelSlots}, minmax(0, 1fr))`}} role="group" aria-label="Choisir un duel du premier tour">{visibleDuels.map(duel => <button key={duel.key} type="button" aria-pressed={activeDuel === duel.key} onClick={() => selectDuel(duel.key)}><strong>{short(duel.candidates[0])}</strong><span>– {short(duel.candidates[1])}</span><b>{pct(duel.count / total * 100)}</b>{duel.key === observedDuel?.key && <small>✓ observé</small>}</button>)}{duelRemainder.length > 0 && <button type="button" onClick={() => {setShowAll("duels"); setDetail(null); setShock(null);}}><strong>Autres</strong><span>{duelRemainder.length} duels</span><b>{pct(duelRemainder.reduce((n,d) => n+d.count,0) / total * 100)}</b></button>}</div>
      <div className="between-caption" style={{top:interY-24}}>ENTRE LES DEUX TOURS · exemple {example.seed} · dates indicatives</div>
      {example.runoff.shocks.map((shock, i) => <button type="button" key={shock.id} className="continuous-event simulated runoff-row" style={{top:interY + (i+1) * (secondY-interY)/4}} onClick={() => {setDetail(null); setShowAll(null); setShock(shock.id);}}><span className="event-date">{shockDate(i)}</span><span className="event-symbol"/><span className="event-title"><span className="sr-only">Fictif : </span>{shock.title}</span></button>)}
      <div id="second-tour" className="continuous-rule" style={{top:secondY}}><span>SECOND TOUR · {frDate(roundDates.second, "long", true).toUpperCase()}</span><small>{selectedDuel ? "victoire conditionnelle au duel" : "fréquence des vainqueurs"}</small></div>
      <div className="outcome-columns winners" style={{top:secondY+14, ...columnsBox, gridTemplateColumns:`repeat(${winnerSlots}, minmax(0, 1fr))`}} role="group" aria-label="Choisir un vainqueur du second tour">{visibleWinners.map(winner => {const n = selectedDuel ? (selectedDuel.wins[winner.candidate] ?? 0) : winner.count; const denominator = selectedDuel ? selectedDuel.count : total; return <button key={winner.candidate} type="button" aria-pressed={activeWinner === winner.candidate} disabled={n === 0} onClick={() => selectWinner(winner.candidate)}><strong>{short(winner.candidate)}</strong><b>{pct(n / denominator * 100)}</b>{winner.candidate === observed?.winner && <small>✓ élu</small>}</button>;})}{winnerRemainder.length > 0 && <button type="button" onClick={() => {setShowAll("winners"); setDetail(null); setShock(null);}}><strong>Autres</strong><span>{winnerRemainder.length} candidats</span><b>{pct(winnerRemainder.reduce((n,w) => n+(selectedDuel ? (selectedDuel.wins[w.candidate] ?? 0) : w.count),0) / (selectedDuel ? selectedDuel.count : total) * 100)}</b></button>}</div>
    </div>
    {shock && <Sheet className="event-sheet" label="Détail de l’événement fictif" onClose={() => setShock(null)}><div className="sheet-header"><div><p className="possibility-kicker">ENTRE LES DEUX TOURS · FICTIF</p><h2>{example.runoff.shocks.find(item => item.id === shock)?.title}</h2></div><button className="sheet-close" type="button" onClick={() => setShock(null)} aria-label="Fermer le détail">×</button></div><p>Choc hypothétique de l’exemple {example.seed}, appliqué aux transferts des électeurs des candidats éliminés. Il ne décrit pas un événement réel.</p></Sheet>}
    {showAll && <Sheet className="choice-sheet" label={showAll === "duels" ? "Tous les duels" : "Tous les vainqueurs"} onClose={() => setShowAll(null)}><div className="sheet-header"><h2>{showAll === "duels" ? "Tous les duels simulés" : "Tous les vainqueurs simulés"}</h2><button className="sheet-close" type="button" onClick={() => setShowAll(null)} aria-label="Fermer">×</button></div><div className="choice-list">{showAll === "duels" ? ensemble.duels.map(duel => <button type="button" key={duel.key} onClick={() => selectDuel(duel.key)}><span>{duel.candidates.map(name).join(" – ")}</span><b>{pct(duel.count / total * 100)}</b></button>) : ensemble.winners.map(winner => { const n = selectedDuel ? (selectedDuel.wins[winner.candidate] ?? 0) : winner.count; return <button type="button" key={winner.candidate} disabled={n === 0} onClick={() => selectWinner(winner.candidate)}><span>{name(winner.candidate)}</span><b>{pct(n / (selectedDuel ? selectedDuel.count : total) * 100)}</b></button>; })}</div></Sheet>}
    {detail && <Sheet className="route-sheet" label={detail === "duel" ? "Détail du duel" : "Détail du vainqueur"} onClose={() => setDetail(null)}><div className="sheet-header"><div><p className="possibility-kicker">{detail === "duel" && showDuel ? `DUEL · ${pct(showDuel.count / total * 100)} DES TIRAGES` : showWinner ? `VAINQUEUR · ${selectedDuel ? `${pct((selectedDuel.wins[showWinner.candidate] ?? 0) / selectedDuel.count * 100)} SI LE DUEL ${selectedDuel.candidates.map(short).join(" – ").toLocaleUpperCase("fr-FR")} A LIEU` : `${pct(showWinner.count / total * 100)} DES TIRAGES`}` : "SÉLECTION"}</p><h2>{detail === "duel" ? showDuel?.candidates.map((id, i) => <Fragment key={id}>{i > 0 && " – "}<span className="whole-name">{name(id)}</span></Fragment>) : `${name(showWinner?.candidate ?? "")} l’emporte`}</h2></div><button className="sheet-close" type="button" onClick={() => setDetail(null)} aria-label="Fermer le détail">×</button></div>
      {detail === "duel" && showDuel ? <>
        <h3>Qui gagne si ce duel a lieu</h3>
        <div className="duel-split">
          <div>{showDuel.candidates.map(id => <span key={id}>{name(id)} <b>{pct((showDuel.wins[id] ?? 0) / showDuel.count * 100)}</b></span>)}</div>
          <i aria-hidden="true"><em style={{width:`${(showDuel.wins[showDuel.candidates[0]] ?? 0) / showDuel.count * 100}%`}}/></i>
        </div>
        <h3>Exemple {example.seed}</h3>
        <table className="duel-example"><thead><tr><th scope="col">Finaliste</th><th scope="col">Départ</th><th scope="col">1er tour</th><th scope="col">2nd tour</th></tr></thead><tbody>{exampleTop.map(([id,value]) => <tr key={id} className={example.runoff.winner === id ? "is-winner" : ""}><th scope="row">{name(id)}{example.runoff.winner === id && <small>ÉLU</small>}</th><td>{baseline[id] === undefined ? "—" : pct(baseline[id]*100)}</td><td>{pct(value*100)}</td><td>{pct((example.runoff.shares[id] ?? 0)*100)}</td></tr>)}</tbody></table>
        {topEvents.length > 0 && <>
          <h3>Ce qui a le plus bougé ces deux candidats</h3>
          <ol className="route-events top-events">{topEvents.map(event => <li key={event.key}><time dateTime={weekStart(ensemble, event.week)} title="Début de la semaine">{weekDate(event.week)}</time><span>{event.label}</span><b>{event.impact.map(line => <span key={line}>{line}</span>)}</b></li>)}</ol>
          <p className="sheet-note">Effet sur les inscrits au 1er tour. Ces effets restent petits : les écarts entre tirages viennent surtout de la dérive et de l’erreur de sondage.</p>
        </>}
        <details className="duel-events"><summary>Voir tous les événements de cet exemple</summary><ol className="route-events">{rows.map((event,i) => <li key={`${event.week}-${i}`} className={isVoid(event) ? "is-void" : ""}><time dateTime={weekStart(ensemble, event.week)} title="Début de la semaine">{i > 0 && rows[i - 1].week === event.week ? "" : weekDate(event.week)}</time><span><b>{eventName(event.type)}</b>{event.count > 1 && <span className="event-count">×{event.count}</span>}{event.actors.length > 0 && ` · ${who(event.actors)}`}</span></li>)}{example.runoff.shocks.map((shock, i) => <li key={shock.id}><time>{shockDate(i)}</time><span><b>{shock.title}</b> · {Math.abs(shock.logOddsShift) < .005 ? "effet proche de zéro" : `favorable à ${name(example.runoff.finalists[shock.logOddsShift > 0 ? 0 : 1])}`}</span></li>)}</ol></details>
        <p className="sheet-note">Départ et 1er tour en part des inscrits, 2nd tour en part des suffrages exprimés. Exemple fictif : certains paramètres sont ajustés sur des sondages passés, d’autres sont supposés.</p>
      </> : showWinner && <>
        <table className="duel-example"><thead><tr><th scope="col">Face à</th>{([["held", "Ce duel a lieu"], ["won", `${short(showWinner.candidate)} le gagne`]] as const).map(([column, label]) => { const on = sort.column === column; return <th key={column} scope="col" aria-sort={on ? sort.up ? "ascending" : "descending" : "none"}><button type="button" onClick={() => setSort({ column, up: on && !sort.up })}>{label} <span aria-hidden="true">{on ? sort.up ? "▲" : "▼" : "↕"}</span></button></th>; })}</tr></thead><tbody>{ensemble.duels.filter(duel => duel.candidates.includes(showWinner.candidate)).sort((a, b) => { const value = (duel: typeof a) => sort.column === "held" ? duel.count : (duel.wins[showWinner.candidate] ?? 0) / duel.count; return (value(a) - value(b)) * (sort.up ? 1 : -1); }).map(duel => <tr key={duel.key}><th scope="row"><button type="button" onClick={() => selectDuel(duel.key)}>{name(duel.candidates.find(id => id !== showWinner.candidate)!)}</button></th><td>{pct(duel.count / total * 100)}</td><td>{pct((duel.wins[showWinner.candidate] ?? 0) / duel.count * 100)}{duel.count < 20 && <small> ({duel.wins[showWinner.candidate] ?? 0}/{duel.count})</small>}</td></tr>)}</tbody></table>
        <p className="sheet-note">« Ce duel a lieu » : part des {count(total)} tirages. « {short(showWinner.candidate)} le gagne » : part des tirages de ce duel seulement.</p>
      </>}
    </Sheet>}
    {!detail && picked && <div className="selection-pill"><span>{`Parcours · ${example.runoff.finalists.map(short).join(" – ")} → ${short(example.runoff.winner)}`}</span><button type="button" onClick={() => setDetail("duel")} aria-label="Ouvrir le détail">+</button><button type="button" onClick={clearSelection} aria-label="Effacer la sélection">×</button></div>}
    {!detail && selectionKind && (activeDuel || activeWinner) && <div className="selection-pill"><span>{activeDuel ? `Duel · ${showDuel?.candidates.map(short).join(" – ")}${activeWinner ? ` → ${short(activeWinner)}` : ""}` : `Vainqueur · ${short(activeWinner!)}`}</span><button type="button" onClick={() => setDetail(selectionKind)} aria-label="Ouvrir le détail">+</button><button type="button" onClick={clearSelection} aria-label="Effacer la sélection">×</button></div>}
  </section>;
}
