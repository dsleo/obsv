import type { Metadata } from "next";
import { ScenarioHome } from "../../components/trajectories/ScenarioHome";
import { RadarHeader } from "../../components/radar/RadarHeader";
import { pageMetadata } from "../../lib/metadata";
import "../../components/radar/radar.css";

export const metadata: Metadata = pageMetadata(
  "Scénarios conditionnels",
  "Résultats et méthode des campagnes présidentielles simulées de 2017, 2022 et 2027.",
);

export default function ScenariosPage() {
  return (
    <>
      <RadarHeader active="scenario" />
      <ScenarioHome />
    </>
  );
}
