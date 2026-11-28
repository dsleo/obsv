"use client";

import { useState } from "react";
import { sitePath } from "../../lib/paths";
import { formatPoints, type PointSignal } from "../../lib/radar/pointSignalTypes";
import "./impact.css";

type FeaturedEvent = {
  id: string;
  title: string;
  shortDate: string;
  isoDate: string;
  pollDay: number;
  signals: PointSignal[];
};
const lowerFirst = (text: string) => text.charAt(0).toLocaleLowerCase("fr-FR") + text.slice(1);

export function ImpactHome({ events }: { events: FeaturedEvent[] }) {
  const [eventIndex, setEventIndex] = useState(Math.max(0, events.length - 1));
  const activeIndex = Math.min(eventIndex, Math.max(0, events.length - 1));
  const event = events[activeIndex];
  const lead = event?.signals[0];

  return (
    <section className="impact" aria-label="Effets simulés des événements">
      <header className="impact-intro">
        <h1 className="impact-title">Quand l’actualité tombe, <em>qui change d’avis ?</em></h1>
        <p>Nous simulons comment les événements de la campagne déplacent les intentions de vote des Français.</p>
      </header>

      {event && lead ? (
        <div className="impact-hero-wrap">
          <article className="impact-hero">
            <div className="impact-hero-meta">
              <span className="impact-kicker">Simulation</span>
              <time dateTime={event.isoDate}>{event.shortDate}</time>
            </div>
            <div className="impact-hero-layout">
            <div className="impact-hero-event-title">
              <span className="impact-label">L’événement</span>
              <a href={sitePath(`/events/${event.id}`)} title={event.title}>{event.title}</a>
            </div>
            <div className="impact-hero-effect">
              <div className="impact-hero-leadline">
                <p className="impact-hero-what"><strong>{lead.label}</strong> {lead.points > 0 ? "gagne" : "perd"}</p>
                <b className="impact-hero-value">{formatPoints(lead.points)}</b>
                <p className="impact-hero-suffix">chez les</p>
              </div>
              <p className="impact-hero-who">{lowerFirst(lead.segmentName)}</p>
            </div>
          </div>
          </article>
        </div>
      ) : (
        <p className="impact-empty">Rien de notable dans les simulations pour l’instant.</p>
      )}

      {event && events.length > 1 && (
        <div className="impact-event-slider" aria-label="Parcourir les événements avec un effet simulé">
          <div className="impact-event-selection">
            <time dateTime={event.isoDate}>{event.shortDate}</time>
          </div>
          <input
            id="impact-event"
            type="range"
            min={0}
            max={events.length - 1}
            step={1}
            value={activeIndex}
            aria-label="Événement affiché"
            aria-valuetext={`${event.shortDate} · ${event.title}`}
            onChange={(e) => setEventIndex(Number(e.target.value))}
          />
        </div>
      )}

    </section>
  );
}
