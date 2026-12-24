/**
 * Precompute, once, how each persona of the frozen 200-persona panel reacts to each
 * campaign event *about a named candidate*, plus neutral control events. The ensemble
 * applies these cells without further model calls (scripts/trajectories/event_cells.py).
 *
 * Run it twice: the second time with OBSV_ROSTER_JSON pointing to the candidate roster
 * where the "le-pen" slot is named "Jordan Bardella", for the replacement cells.
 *
 * One checkpoint per cell makes a run resumable. Synthetic personas and model
 * responses: a scenario input, not measured voter behaviour.
 *
 *   OBSV_PROVIDER_ATTEMPT_LIMIT=12000 OBSV_PROVIDER_AUDIT_PATH=<run>/provider-attempts.jsonl \
 *   node --env-file-if-exists=.env --env-file-if-exists=.env.local --import tsx \
 *     scripts/trajectories/generate-event-cells.ts [--only 'proposal|attal,placebo|1'] [--dry-run]
 */
import { createHash } from "node:crypto";
import { access, mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";
import { evaluateDiagnosticSimplexEvent, type CurrentStateMap } from "../../pipeline/radar/probabilisticResponse";
import { hydrate, loadPersonas } from "../../pipeline/radar/personaIndex";
import { resolvedModels } from "../../pipeline/radar/openaiStructured";
import { pollCandidates } from "../../src/data/chartData";

const PANEL = "data/trajectories/persona-panel/explorer-panel-200-v1.json";
const RUN = "data/trajectories/runs/fr-2027-event-cells-v1";
const LIBRARY = "configs/trajectories/event-cells-2027-v1.json";
const AS_OF = "2026-12-15";

const CANDIDATE_EVENTS: Record<string, string> = {
  campaign_visit: "{name} effectue un déplacement de campagne très suivi, à la rencontre d'habitants, de commerçants et d'élus locaux.",
  proposal: "{name} présente une nouvelle proposition phare de son programme présidentiel, détaillée, chiffrée et largement reprise par les médias.",
  statement: "{name} fait une déclaration de fond sur la politique à mener pour le pays, largement reprise dans les médias.",
  proposal_unpopular: "{name} présente une nouvelle proposition phare de son programme présidentiel, qui demande des efforts à une grande partie des Français et suscite une vive opposition, largement reprise par les médias.",
  statement_unpopular: "{name} fait une déclaration sur la politique à mener pour le pays qui choque une partie de l'opinion, largement reprise dans les médias.",
  campaign_interview: "{name} accorde un long entretien de campagne à la télévision, à une heure de grande écoute.",
  endorsement: "Une personnalité politique de premier plan annonce publiquement son soutien à la candidature de {name}.",
  agreement_ratified: "Le parti de {name} ratifie un accord électoral avec un parti partenaire, qui soutiendra sa candidature.",
  judicial_matter_opened: "La justice est saisie d'une affaire visant la campagne de {name} ; aucune mise en cause n'est établie à ce stade.",
  investigation_opened: "Le parquet annonce l'ouverture d'une enquête concernant {name}, qui conteste tout manquement et bénéficie de la présomption d'innocence.",
  charge_issued: "Une mise en examen de {name} est annoncée ; les faits sont contestés, la présomption d'innocence s'applique et la candidature est maintenue.",
  decision_issued: "Un tribunal rend un jugement défavorable à {name}, qui annonce faire appel et maintient sa candidature.",
  appeal_filed: "{name} fait appel d'une décision de justice et maintient sa candidature.",
  debate_strong: "Lors d'un débat télévisé entre les candidats, {name} est très largement jugé comme ayant été le plus convaincant.",
  debate_weak: "Lors d'un débat télévisé entre les candidats, {name} est très largement jugé en difficulté et peu convaincant.",
};
// Stronger versions of the same events: same kind of fact, larger scale or severity.
// The ordinary version is the template above, under the cell id without a level.
const LEVEL_EVENTS: Record<string, [high: string, extreme: string]> = {
  campaign_visit: [
    "Le déplacement de campagne de {name} tourne à l'événement national : des foules nombreuses, des images reprises par toutes les chaînes pendant plusieurs jours.",
    "Le déplacement de campagne de {name} provoque un élan populaire exceptionnel : des dizaines de milliers de personnes, un moment considéré comme le tournant de la campagne, dont tout le pays parle pendant une semaine."],
  proposal: [
    "{name} présente une mesure majeure de son programme, qui concerne le quotidien de millions de Français et domine le débat public pendant plusieurs jours.",
    "{name} présente la mesure la plus marquante de toute la campagne, qui concerne directement presque tous les Français ; le pays ne parle que de cela pendant une semaine."],
  statement: [
    "{name} prononce un discours remarqué sur la politique à mener pour le pays, qui domine le débat public pendant plusieurs jours.",
    "{name} prononce un discours solennel sur la politique à mener pour le pays, qui devient le moment le plus commenté de toute la campagne pendant une semaine."],
  proposal_unpopular: [
    "{name} présente une mesure majeure qui pèserait sur le quotidien de millions de Français ; son rejet domine le débat public pendant plusieurs jours.",
    "{name} présente la mesure la plus rejetée de toute la campagne, qui pénaliserait presque tous les Français ; le pays ne parle que de cela pendant une semaine."],
  statement_unpopular: [
    "{name} tient sur un sujet central des propos qui suscitent une vive polémique nationale pendant plusieurs jours.",
    "{name} tient des propos jugés inacceptables bien au-delà de ses adversaires, y compris dans son propre camp ; la polémique domine toute la campagne pendant une semaine."],
  campaign_interview: [
    "{name} réalise devant une audience record une prestation télévisée très remarquée, commentée pendant plusieurs jours.",
    "{name} réalise devant plus de quinze millions de téléspectateurs une prestation télévisée jugée historique, qui devient le tournant de la campagne."],
  endorsement: [
    "Plusieurs figures politiques nationales de premier plan, dont un ancien Premier ministre, annoncent ensemble leur soutien à la candidature de {name}.",
    "Un ancien président de la République et le principal rival de son camp annoncent leur ralliement total à {name}, qui devient le seul candidat de tout son camp."],
  agreement_ratified: [
    "Le parti de {name} scelle un accord avec plusieurs partis importants, qui renoncent à toute candidature concurrente et font campagne avec {name}.",
    "Tous les partis de son camp s'unissent derrière {name} dans une coalition historique, avec un programme commun et une campagne commune."],
  judicial_matter_opened: [
    "Des révélations de presse détaillées, documents à l'appui, conduisent la justice à se saisir d'une affaire de financement visant directement {name} ; aucune mise en cause n'est établie à ce stade.",
    "Un scandale d'une ampleur exceptionnelle, enregistrements à l'appui, met directement en cause {name} dans une affaire de corruption ; la justice est saisie, aucune culpabilité n'est établie."],
  investigation_opened: [
    "Le parquet national financier ouvre une enquête pour détournement de fonds publics visant {name}, avec perquisitions à son domicile et au siège de son parti ; la présomption d'innocence s'applique.",
    "Une vaste enquête pour corruption aggravée et enrichissement personnel vise {name} : perquisitions, plusieurs proches en garde à vue, nouvelles révélations chaque jour ; la présomption d'innocence s'applique."],
  charge_issued: [
    "{name} est mis en examen pour détournement de fonds publics et placé sous contrôle judiciaire ; une partie de ses soutiens demande son retrait, {name} maintient sa candidature.",
    "{name} est mis en examen pour corruption et détournement massif de fonds publics, preuves matérielles rendues publiques ; ses principaux soutiens l'abandonnent et {name} maintient sa candidature."],
  decision_issued: [
    "Un tribunal condamne {name} à une peine de prison avec sursis et à une forte amende pour détournement de fonds publics ; {name} fait appel et maintient sa candidature.",
    "Un tribunal condamne {name} à de la prison ferme pour corruption, après des preuves accablantes largement diffusées ; son propre camp se déchire et {name} fait appel en maintenant sa candidature."],
  appeal_filed: [
    "{name} fait appel d'une condamnation lourde, avec une défense largement relayée qui sème le doute sur le jugement, et maintient sa candidature.",
    "{name} fait appel d'une condamnation très lourde ; des éléments nouveaux et spectaculaires discréditent l'accusation aux yeux de beaucoup, et {name} maintient sa candidature."],
  debate_strong: [
    "Lors du grand débat télévisé, {name} domine nettement ses adversaires ; les extraits tournent en boucle pendant plusieurs jours.",
    "Lors d'un débat regardé par plus de quinze millions de personnes, {name} écrase ses adversaires dans un moment considéré comme historique, qui bouleverse la campagne."],
  debate_weak: [
    "Lors du grand débat télévisé, {name} commet une erreur grave, incapable de répondre sur son propre programme ; l'extrait tourne en boucle pendant plusieurs jours.",
    "Lors d'un débat regardé par plus de quinze millions de personnes, {name} s'effondre complètement et quitte le plateau avant la fin ; son propre camp s'interroge publiquement sur sa candidature."],
};
const LEVELS = ["high", "extreme"] as const;
const GENERAL_EVENTS: Record<string, string> = {
  "context:security|": "Une série de faits de sécurité graves domine l'actualité nationale pendant plusieurs jours.",
  "context:institutional|": "Une crise institutionnelle au sommet de l'État, avec un gouvernement fragilisé au Parlement, domine l'actualité.",
  "context:social|": "Un mouvement social d'ampleur, avec grèves et manifestations dans tout le pays, domine l'actualité.",
  "context:justice|": "Une affaire judiciaire très médiatisée, sans lien avec les candidats, relance le débat sur la justice.",
  "context:economy|": "De mauvais chiffres sur le pouvoir d'achat et l'emploi dominent l'actualité économique.",
  // Neutral controls: whatever they move is model drift, subtracted from every other cell.
  "placebo|1": "Météo-France annonce un temps nuageux avec quelques éclaircies pour la fin de la semaine.",
  "placebo|2": "La Poste met en vente un nouveau timbre consacré aux phares du littoral.",
  "placebo|3": "Une mairie annonce de nouveaux horaires d'ouverture pour son accueil du public.",
};

const GENERAL_LEVELS: Record<string, [high: string, extreme: string]> = {
  "context:security|": [
    "Un attentat meurtrier frappe le pays et domine toute l'actualité pendant plus d'une semaine.",
    "Une vague d'attentats simultanés fait des centaines de victimes ; l'état d'urgence est déclaré et la sécurité devient le seul sujet de la campagne."],
  "context:institutional|": [
    "Le gouvernement est renversé à l'Assemblée et aucune majorité ne se dégage pour le remplacer.",
    "Crise de régime : gouvernement renversé, budget bloqué, démission réclamée au président, et les institutions paraissent paralysées depuis des semaines."],
  "context:social|": [
    "Un mouvement social massif bloque le pays depuis deux semaines, avec des violences en marge des manifestations.",
    "Un soulèvement social d'une ampleur historique paralyse le pays : grève générale, pénuries, émeutes quotidiennes et couvre-feux."],
  "context:justice|": [
    "Un scandale judiciaire majeur, impliquant de hauts responsables publics sans lien avec les candidats, indigne l'opinion.",
    "Un scandale de corruption d'État sans précédent, sans lien avec les candidats, ébranle toute la classe politique et la confiance dans la justice."],
  "context:economy|": [
    "L'économie entre en récession, les prix flambent et de grands plans de licenciements se multiplient.",
    "Une crise financière brutale frappe le pays : faillites en chaîne, chômage en forte hausse, pouvoir d'achat qui s'effondre."],
};

const argument = (name: string) => {
  const index = process.argv.indexOf(name);
  return index < 0 ? undefined : process.argv[index + 1];
};
const sha = (value: string | Buffer) => createHash("sha256").update(value).digest("hex");
const exists = (file: string) => access(file).then(() => true, () => false);

type Transfer = [string, string, number];
type Cell = { id: string; stimulus: string; transfers: Record<string, Transfer>; models: string[] };

/** Recover the single transfer (source, destination, fraction of source) from before/after states. */
function transferOf(before: Record<string, number>, after: Record<string, number>): Transfer | null {
  const delta = Object.keys(before).map((key) => [key, after[key] - before[key]] as const).sort((a, b) => a[1] - b[1]);
  const [source, lost] = delta[0];
  if (lost > -1e-9) return null;
  return [source, delta[delta.length - 1][0], Math.round(Math.min(1, -lost / before[source]) * 1e5) / 1e5];
}

async function main() {
  const panelBytes = await readFile(PANEL);
  const panel = JSON.parse(panelBytes.toString("utf8")) as { states: CurrentStateMap; weights: Record<string, number> };
  const personaIndex = process.env.RADAR_PERSONA_INDEX;
  if (!personaIndex) throw new Error("RADAR_PERSONA_INDEX is required");

  // Bardella takes over Le Pen's ballot slot in some draws: run once more with the slot renamed.
  const bardella = process.env.OBSV_ROSTER_JSON !== undefined;
  const events: { id: string; stimulus: string }[] = [];
  for (const [type, template] of Object.entries(CANDIDATE_EVENTS)) {
    for (const candidate of pollCandidates) {
      if (bardella && candidate.id !== "le-pen") continue;
      const name = bardella ? "Jordan Bardella" : candidate.name;
      const id = `${type}|${bardella ? "bardella" : candidate.id}`;
      for (const [suffix, text] of [["", template], ...LEVELS.map((level, i) => [`|${level}`, LEVEL_EVENTS[type][i]])]) {
        events.push({ id: id + suffix, stimulus: text.replaceAll("{name}", name) });
      }
    }
  }
  if (!bardella) {
    events.push(...Object.entries(GENERAL_EVENTS).map(([id, stimulus]) => ({ id, stimulus })));
    for (const [id, texts] of Object.entries(GENERAL_LEVELS)) {
      events.push(...LEVELS.map((level, i) => ({ id: `${id}${level}`, stimulus: texts[i] })));
    }
  }
  const only = argument("--only")?.split(",");
  const work = only ? events.filter((event) => only.includes(event.id)) : events;
  if (only && work.length !== only.length) throw new Error("--only names an unknown cell");

  const batch = 4;
  const calls = work.length * Math.ceil(Object.keys(panel.states).length / batch);
  if (process.argv.includes("--dry-run")) {
    console.log(JSON.stringify({ cells: work.length, expectedRequests: calls }));
    return;
  }
  await mkdir(path.join(RUN, "cells"), { recursive: true });
  const cellFile = (id: string) => path.join(RUN, "cells", `${sha(id).slice(0, 16)}.json`);

  let next = 0;
  let done = 0;
  const failed: string[] = [];
  await Promise.all(Array.from({ length: Number(argument("--concurrency") ?? 6) }, async () => {
    while (next < work.length) {
      const { id, stimulus } = work[next++];
      const file = cellFile(id);
      if (await exists(file)) {
        const saved = JSON.parse(await readFile(file, "utf8")) as Cell;
        if (saved.stimulus !== stimulus) throw new Error(`Checkpoint ${id} was made for another stimulus`);
        done++;
        continue;
      }
      try {
        const result = await evaluateDiagnosticSimplexEvent(
          { title: stimulus, description: stimulus, occurredAt: AS_OF },
          panel.states, { seed: id, personaIndex, batch, concurrency: 4 });
        const transfers: Record<string, Transfer> = {};
        for (const [persona, after] of Object.entries(result.responses)) {
          const transfer = transferOf(panel.states[persona], after);
          if (transfer) transfers[persona] = transfer;
        }
        const cell: Cell = { id, stimulus, transfers, models: [...resolvedModels] };
        await writeFile(`${file}.tmp`, JSON.stringify(cell));
        await rename(`${file}.tmp`, file);
        console.log(`${++done}/${work.length} ${id}: ${Object.keys(transfers).length} personas moved`);
      } catch (error) {
        failed.push(id);
        console.error(`${id} failed: ${error instanceof Error ? error.message : error}`);
      }
    }
  }));
  if (failed.length) throw new Error(`${failed.length} cells failed (rerun to resume): ${failed.join(", ")}`);

  // Bundle every checkpoint present, so partial and Bardella runs add up to one library.
  const { personas: indexed } = await loadPersonas(personaIndex);
  const wanted = indexed.filter((persona) => persona.id in panel.states);
  const personas = Object.fromEntries((await hydrate(personaIndex, wanted)).map((p) => [p.id,
    { age: p.age, sex: p.sex, weight: panel.weights[p.id], state: panel.states[p.id] }]));
  const all = [
    ...Object.keys(CANDIDATE_EVENTS).flatMap((type) => [...pollCandidates.map((c) => c.id), "bardella"]
      .flatMap((c) => ["", ...LEVELS.map((level) => `|${level}`)].map((suffix) => `${type}|${c}${suffix}`))),
    ...Object.keys(GENERAL_EVENTS),
    ...Object.keys(GENERAL_LEVELS).flatMap((id) => LEVELS.map((level) => `${id}${level}`)),
  ];
  const cells: Record<string, { stimulus: string; transfers: Record<string, Transfer> }> = {};
  const models = new Set<string>();
  for (const id of all) {
    if (!(await exists(cellFile(id)))) continue;
    const cell = JSON.parse(await readFile(cellFile(id), "utf8")) as Cell;
    cells[id] = { stimulus: cell.stimulus, transfers: cell.transfers };
    cell.models.forEach((model) => models.add(model));
  }
  await writeFile(LIBRARY, `${JSON.stringify({
    schemaVersion: 1,
    evidenceGrade: "synthetic_scenario",
    description: "Per-persona single vote transfers for events about named candidates, with neutral controls.",
    panelSha256: sha(panelBytes), responseFormat: "simplex-transfer", models: [...models], asOf: AS_OF,
    personas, cells,
  })}\n`);
  console.log(`Wrote ${LIBRARY}: ${Object.keys(cells).length} cells`);
}

main().catch((error: unknown) => { console.error(error); process.exitCode = 1; });
