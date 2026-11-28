import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import {
  candidateLatestDate,
  dayToIso,
  FIRST_POLL_DAY,
  formatShortDate,
  LAST_POLL_DAY,
  pollCandidates,
  pollWindowLabel,
} from "../../data/radarData";
import { publishedEvents } from "../../lib/radar/publishedEvents";
import { pointSignalsForEvent } from "../../lib/radar/pointSignals";
import { currentPollValue, formatPct, getSmoothedPollValue } from "../../lib/chart";
import { CandidateChart } from "./CandidateChart";
import { CandidateImpacts, type PointRow } from "./CandidateImpacts";
import { NewsMasthead } from "../events/NewsMasthead";
import "../events/event-pages.css";
import "./candidates.css";

export function CandidateDetail({ candidateId }: { candidateId: string }) {
  const candidate = pollCandidates.find((entry) => entry.id === candidateId);
  if (!candidate) return null;

  const first = getSmoothedPollValue(candidate.id, FIRST_POLL_DAY);
  const current = currentPollValue(candidate.id);
  const netChange = current !== null && first !== null ? current - first : null;
  const rows = publishedEvents.flatMap((event): PointRow[] => {
    const signal = pointSignalsForEvent(event.id).find((row) => row.candidate === candidate.id);
    return signal ? [{
      id: event.id,
      title: event.title,
      tag: event.tag,
      shortDate: event.shortDate,
      pollDay: event.pollDay,
      subgroup: signal.segmentName,
      points: signal.points,
      low: signal.low,
      high: signal.high,
    }] : [];
  });
  const eventIds = [...rows].sort((a, b) => Math.abs(b.points) - Math.abs(a.points)).slice(0, 5).map((row) => row.id);

  return (
    <main className="news-page candidate-page" id="contenu">
      <NewsMasthead section="CANDIDATS" />
      <article className="candidate-article">
        <Link href="/candidates" className="news-back-link">
          <ArrowLeft size={14} /> Tous les candidats
        </Link>
        <header className="candidate-profile-heading">
          <span className="candidate-party-line">
            <i style={{ backgroundColor: candidate.color }} /> {candidate.party}
          </span>
          <h1>{candidate.name}</h1>
          <div className="candidate-profile-stats">
            <span>
              <small>INTENTIONS DE VOTE</small>
              <strong>{current === null ? "—" : `${formatPct(current)} %`}</strong>
            </span>
            <span>
              <small>
                ÉVOLUTION DEPUIS LE {formatShortDate(dayToIso(FIRST_POLL_DAY)).toUpperCase()}
              </small>
              <strong className={(netChange ?? 0) >= 0 ? "candidate-up" : "candidate-down"}>
                {netChange === null
                  ? "—"
                  : `${netChange >= 0 ? "+" : "−"}${formatPct(Math.abs(netChange))} pts`}
              </strong>
            </span>
          </div>
          <p className="candidate-data-note">
            Dernier terrain pour {candidate.name} :{" "}
            {candidateLatestDate(candidate.id)
              ? formatShortDate(candidateLatestDate(candidate.id)!)
              : "aucun sondage"}
            .
          </p>
        </header>

        <section className="candidate-chart-section">
          <div className="candidate-section-heading">
            <h2>Évolution des intentions de vote</h2>
            <span>{pollWindowLabel}</span>
          </div>
          <CandidateChart
            candidateId={candidate.id}
            color={candidate.color}
            eventIds={eventIds}
          />
        </section>

        <section className="candidate-impacts">
          <p className="candidate-data-note">
            Les événements ci-dessous ont fait bouger les intentions de vote simulées pour {candidate.name}, dans au moins un sous-groupe de profils synthétiques. Ce n’est pas une mesure de l’intention réelle des électeurs.
          </p>
          <CandidateImpacts rows={rows} />
          <p className="candidate-data-note">
            Le chiffre est l’écart moyen d’intentions de vote exprimées, avec et sans l’événement, sur les 24 profils du sous-groupe où l’effet est le plus fort. Un effet est retenu à partir de 0,5 point, si son intervalle de confiance à 95 % exclut zéro.
          </p>
        </section>
      </article>
    </main>
  );
}
