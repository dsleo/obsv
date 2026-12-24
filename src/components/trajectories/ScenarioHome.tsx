"use client";

import Link from "next/link";
import history from "../../data/scenario-history.json";
import results from "../../data/scenario-election-results.json";
import { ElectionRounds, percent } from "./ElectionRounds";
import { YearSwitch } from "./YearSwitch";
import { useEnsemble, useYear } from "./useYear";
import { candidateName, frDate } from "./ensemble-data";
import "./possibility-graph.css";
import "./scenario-home.css";

export function ScenarioHome() {
  const [year, setYear] = useYear();
  const ensemble = useEnsemble(year);
  if (!ensemble) return <main id="contenu" className="possibility scenario-home"><YearSwitch year={year} onChange={setYear} /><p role="status">Chargement de {year}…</p></main>;
  const person = (id: string) => candidateName(ensemble, id);
  const past = year === 2027 ? null : results[String(year) as "2017" | "2022"];
  const events: { date: string; title: string; url?: string }[] = year === 2017 ? history.events2017 : year === 2022 ? history.events2022 : [];

  return <main id="contenu" className="possibility scenario-home">
    <header className="possibility-intro"><p className="possibility-kicker">Présidentielle française</p><h1>Les chemins de l’Élysée</h1><p>Des milliers de campagnes fictives, jouées jusqu’au second tour. Ni un sondage, ni une prévision.</p></header>
    <div className="home-controls">
      <YearSwitch year={year} onChange={setYear} />
      <Link className="explore-link" href={year === 2027 ? "/scenarios/trajectoires/" : `/scenarios/trajectoires/?annee=${year}`}>Explorer les trajectoires →</Link>
    </div>
    <ElectionRounds year={year} ensemble={ensemble} />
    {year === 2027 && <details className="home-more"><summary>Et selon qui est candidat ?</summary>
      <p>Chaque ligne reprend les sondages testant exactement ces candidats parmi Attal, Philippe, Retailleau et Lisnard. Les configurations ont le même poids : c’est un choix.</p>
      <ul className="home-lineups">{ensemble.lineups.map(lineup => <li key={lineup.id}>
        <strong>{lineup.openCandidates.map(person).join(", ") || "Aucun des quatre"}</strong>
        <span>{lineup.winners.slice(0, 3).map(winner => `${person(winner.candidate)} ${percent(winner.count / lineup.paths)}`).join(" · ")}</span>
      </li>)}</ul>
    </details>}
    {past && <details className="home-more"><summary>Ce qui s’est passé en {year}</summary>
      <h3>Premier tour</h3>
      <ul className="home-results">{Object.entries(past.results.premier_tour).sort((a, b) => b[1] - a[1]).map(([candidate, value]) => <li key={candidate}><span>{candidate}</span><strong>{percent(value / 100)}</strong></li>)}</ul>
      <h3>La campagne</h3>
      <ol className="home-events">{events.map(event => <li key={`${event.date}-${event.title}`}><time dateTime={event.date}>{frDate(event.date, "short", true)}</time>{event.url ? <a href={event.url} target="_blank" rel="noreferrer">{event.title}</a> : <span>{event.title}</span>}</li>)}</ol>
      <p>Résultats : <a href="https://dapreslessondages.fr/donnees/" target="_blank" rel="noreferrer">D’après les sondages</a> ; sondages : <a href={past.source} target="_blank" rel="noreferrer">{year === 2017 ? "Depuis1958" : "NSPPolls"}</a> ({past.licence}).</p>
    </details>}
    <p className="home-method">L’écart entre les campagnes vient surtout de la dérive de l’opinion et de l’erreur des sondages. Les événements sont inventés ; leurs effets viennent de profils synthétiques. <Link href="/scenarios/methode">Comment c’est calculé →</Link></p>
  </main>;
}
