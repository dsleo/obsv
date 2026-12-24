import type { Metadata } from "next";
import { PossibilityGraph } from "../../../components/trajectories/PossibilityGraph";
import { RadarHeader } from "../../../components/radar/RadarHeader";
import { pageMetadata } from "../../../lib/metadata";
import "../../../components/radar/radar.css";

export const metadata: Metadata = pageMetadata(
  "Trajectoires",
  "Explorez les parcours simulés des campagnes présidentielles de 2017, 2022 et 2027.",
);

export default function TrajectoriesPage() {
  return (
    <>
      <RadarHeader active="scenario" />
      <PossibilityGraph />
    </>
  );
}
