"use client";

import { useState } from "react";
import { formatPoints, type PointSignal } from "../../lib/radar/pointSignalTypes";

const fr = (value: number) => value.toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const signed = (value: number) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${fr(Math.abs(value))}`;

/** One synthetic profile's own words, from the event's analysis file, keyed by segment then candidate. */
export type ProfileQuote = { text: string; profile: string; direction: "toward" | "away" };

export function EventSubpopulationAnalysis({ signals, quotes }: {
  signals: PointSignal[];
  quotes: Record<string, Record<string, ProfileQuote>>;
}) {
  const groups = [...new Set(signals.map((signal) => signal.segmentId))].map((segmentId) => {
    const rows = signals.filter((signal) => signal.segmentId === segmentId).sort((a, b) => Math.abs(b.points) - Math.abs(a.points));
    return { segmentId, name: rows[0].segmentName, rows };
  });
  const [index, setIndex] = useState(0);
  const current = groups[Math.min(index, groups.length - 1)];
  // Only a quote that reacts in the same direction as the measured effect.
  const quoteFor = (signal: PointSignal) => {
    const quote = quotes[signal.segmentId]?.[signal.candidate];
    return quote && (quote.direction === "toward") === (signal.points > 0) ? quote : null;
  };

  return (
    <section className="event-subpopulation" id="analyse-des-publics">
      <div className="event-subpopulation-heading">
        <div>
          <span className="news-kicker">Simulation IA</span>
          <h2>Intentions de vote qui bougent</h2>
        </div>
      </div>
      {groups.length > 0 && (
        <div className="event-rank-results">
          <div className="event-analysis-group-tabs" role="tablist" aria-label="Sous-groupes avec un effet détecté">
            {groups.map((group, groupIndex) => (
              <button
                type="button"
                role="tab"
                aria-selected={groupIndex === index}
                className={groupIndex === index ? "is-active" : undefined}
                key={group.segmentId}
                title={group.name}
                onClick={() => setIndex(groupIndex)}
              >
                <span className="event-analysis-group-index">{groupIndex + 1}</span>
                <span className="event-analysis-group-name">{group.name}</span>
              </button>
            ))}
          </div>
          {current && (
            <div className="event-rank-group" role="tabpanel">
              <h3>{current.name}</h3>
              <ul>
                {current.rows.map((signal) => {
                  const quote = quoteFor(signal);
                  return (
                  <li key={signal.candidate}>
                    <b className={signal.points < 0 ? "is-down" : ""}>{signed(signal.points)}</b>
                    <div>
                      <strong>{signal.label}</strong> {signal.points > 0 ? "gagne" : "perd"} {formatPoints(signal.points)}{" "}
                      <span className="event-rank-ci" title="Intervalle de confiance à 95 %">
                        (entre {fr(Math.min(Math.abs(signal.low), Math.abs(signal.high)))} et {fr(Math.max(Math.abs(signal.low), Math.abs(signal.high)))})
                      </span>{" "}
                      d’intentions de vote après l’événement.
                      {quote && (
                        <figure className="event-analysis-quote">
                          <blockquote>« {quote.text} »</blockquote>
                          <figcaption>{quote.profile} · profil synthétique</figcaption>
                        </figure>
                      )}
                    </div>
                  </li>
                  );
                })}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
