/**
 * Card validation: the JSON Schema for form, and the cross-reference rules for meaning.
 *
 * SPEC §7 draws the line — the schema says whether a card is *shaped* like a card, and this file
 * says whether it *means* anything. A schema cannot know that a test covers a step that does not
 * exist, and a hand-written rule should not be re-checking that `maturity` is a string.
 */
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join, basename } from "node:path";
import { Ajv2020 } from "ajv/dist/2020.js";
import addFormats from "ajv-formats";
import { Card, Finding, frontMatterText, isMap, list, map, text } from "./core.js";
import { cutValues } from "./readYaml.js";

const HERE = dirname(fileURLToPath(import.meta.url));
export const REPO = join(HERE, "..", "..", "..");

const REQUIRED = ["id", "title", "actors", "maturity", "steps", "concurrency", "interfaces", "data", "provenance", "reversibility"];
export const MATURITY = ["conceived", "designed", "implemented", "tested", "in_production", "deprecated"];
const CONCURRENCY_MODES = ["etag_required", "etag_optional", "idempotency_by_header", "idempotency_by_formula", "none_by_design", "none_unexplained", "server_read_version"];
const TRANSPORTS = ["http_rest", "json_rpc", "in_process", "ipc", "ui"];
const TEST_LEVELS = ["unit", "integration", "ui", "contract"];
export const GAP_KINDS = ["unwritten", "harness", "unreachable"];

const OPERATION_ID = /^[a-z0-9]+(\.[a-z0-9-]+){2,}$/;
const STEP_ID = /^s[0-9]+-[a-z0-9-]+$/;

/** maturity level → the evidence key it must carry */
const EVIDENCE_FOR: Record<string, string> = {
  implemented: "implemented",
  tested: "tested",
  in_production: "deployed",
};

let compiled: ((data: unknown) => boolean) & { errors?: any[] } | null = null;
let compiledForm: ((data: unknown) => boolean) & { errors?: any[] } | null = null;

/**
 * Where the published schema is. In the repository it is `schema/` at the root; in a published
 * package it is copied next to the compiled code at build time. Both are the *same file* — the
 * tool never carries a private variant of the schema it claims to implement, because that is how
 * a schema and its implementation quietly start to disagree.
 */
export function schemaPathFor(name = "operation-card.schema.json"): string {
  const packaged = join(HERE, "schema", name);
  return existsSync(packaged) ? packaged : join(REPO, "schema", name);
}

/** Compile the published schema once. */
function schemaValidator(schemaPath = schemaPathFor()) {
  if (compiled) return compiled;
  const ajv = new Ajv2020({ allErrors: true, strict: false });
  addFormats.default ? addFormats.default(ajv as any) : (addFormats as any)(ajv as any);
  compiled = ajv.compile(JSON.parse(readFileSync(schemaPath, "utf8"))) as any;
  return compiled!;
}

/** Validate a card's *form* against the published JSON Schema. */
export function validateSchema(fm: Card): Finding[] {
  const validator = schemaValidator();
  if (validator(fm)) return [];
  return (validator.errors ?? []).map(
    (error: any) =>
      new Finding("schema_violation", `${error.instancePath || "/"} ${error.message}`.trim()),
  );
}

/** Validate a form contract against its published JSON Schema. */
export function validateFormSchema(fm: Card): Finding[] {
  if (!compiledForm) {
    const ajv = new Ajv2020({ allErrors: true, strict: false });
    addFormats.default ? addFormats.default(ajv as any) : (addFormats as any)(ajv as any);
    compiledForm = ajv.compile(
      JSON.parse(readFileSync(schemaPathFor("form-contract.schema.json"), "utf8")),
    ) as any;
  }
  if (compiledForm!(fm)) return [];
  return (compiledForm!.errors ?? []).map(
    (error: any) =>
      new Finding("schema_violation", `${error.instancePath || "/"} ${error.message}`.trim()),
  );
}

/**
 * What the file says and no rule can see (round 38): a value YAML cut at ` #517`. The rules read the
 * values, and there the rest of the sentence is already gone; only the text still has it.
 */
export function validateSource(path: string): Finding[] {
  return cutValues(frontMatterText(path) ?? "").map(
    ({ where, line, mark }) =>
      new Finding(
        "value_cut_by_comment",
        `\`${where}\` (line ${line}) is cut at \`${mark}\`: YAML reads ` +
          "` #` and the rest of the line as a comment — put the value in quotes or in a block (`>-`)",
        "warning",
      ),
  );
}

// ── form contracts ───────────────────────────────────────────────────────────────────────────
//
// Check 5 used to read contracts raw, and the measured failure is quiet in the worst way: a
// contract with `presnts` misspelled lost its whole "must show" section, and every line of it
// resurfaced as SOMEBODY ELSE'S warning — "element rendered but not described". The typo did not
// fail; it changed whose problem it looked like. Same class as the gate that ran `check` without
// `validate` and stayed green on a card with an invented maturity level.
//
// The rules are hand-rolled with named codes — not raw schema output — because the second
// implementation has no schema library, and two implementations must agree on WHAT is wrong,
// not merely that something is.

const FORM_REQUIRED = ["usedesign_form", "id", "screen", "presents"];
const FORM_KEYS = new Set(["usedesign_form", "id", "screen", "page", "entity", "maturity", "states", "presents", "controls", "groups", "removed"]);
const FORM_MATURITY = ["designed", "implemented"];
const STATE_KEYS = new Set(["data", "note"]);
const ELEMENT_KEYS = new Set(["field", "field_pattern", "at_least", "shows", "when", "when_rule", "note"]);
const CONTROL_KEYS = new Set(["control", "control_pattern", "at_least", "calls", "shown_when", "shown_when_rule", "opens", "behaviour", "placement", "note"]);
const GROUP_KEYS = new Set(["group", "role", "contains", "note"]);
const GROUP_ROLES = ["header", "footer", "section", "table", "list", "toolbar", "menu"];
const REMOVED_KEYS = new Set(["control", "was", "verdict"]);

// ── reading a field in its type (1.4.3) ─────────────────────────────────────────────────────
//
// A rule reads a field only in the type the format gives it: a list as a list, a map as a map, an
// id, a reference or a name as a string, a status as an integer. Any other value is absent to the
// rules, and the schema layer names its type. Before, a number where a list belongs threw here
// (`responses: 412`), a string was walked letter by letter as if it were steps, `[]` counted as a
// value here and as nothing in the Python prototype, which stopped with a traceback on most of
// these. An enumeration keeps its own rule: a value outside the list, of whatever type, is reported
// as written. A key is looked up among the map's own keys — `toString` is not an outcome.
// `isMap`, `list`, `map` and `text` live in core.ts since 1.5.1, where `check` reads with them too.
const status = (value: unknown): number | undefined => (Number.isInteger(value) ? (value as number) : undefined);
/** Absent for a required key: not written, null, or an empty string. */
const absent = (value: unknown): boolean => value === undefined || value === null || value === "";
const has = (object: object, key: string): boolean => Object.prototype.hasOwnProperty.call(object, key);

/**
 * One line names ONE anchor or ONE family, never both and never neither. A family (issue #10)
 * is a pattern with `*`; a "pattern" without a wildcard is a literal wearing the wrong key,
 * and would silently match nothing the literal key would have matched.
 *
 * Round 37: one anchor may carry `at_least: 0` — it is there only sometimes — when the line says in
 * words when it is. A desktop application's contracts wrote 51 such elements as families, `save*`
 * for `save`: a star that hides a typo in the name, and a control whose `calls` nothing compares.
 */
function anchorOrFamily(
  line: Record<string, any>,
  literalKey: string,
  patternKey: string,
  ruleKey: string,
  where: string,
  err: (code: string, detail: string) => void,
): string | undefined {
  const literal = text(line[literalKey]);
  const pattern = text(line[patternKey]);
  if (!literal && !pattern) err("missing_required_field", `${where}: \`${literalKey}\` (or \`${patternKey}\`) is absent`);
  if (literal && pattern) {
    err("literal_and_pattern", `${where}: both \`${literalKey}\` and \`${patternKey}\` — one line names one anchor or one family, never both`);
  }
  if (pattern && !pattern.includes("*")) {
    err("pattern_without_wildcard", `${where}: \`${pattern}\` has no \`*\` — a family without a wildcard is a literal; write \`${literalKey}:\``);
  }
  const atLeast = line["at_least"];
  if (atLeast !== undefined && (!Number.isInteger(atLeast) || atLeast < 0)) {
    err("malformed_at_least", `${where}: \`at_least\` must be a non-negative integer, got \`${atLeast}\``);
  }
  if (atLeast !== undefined && !pattern && atLeast !== 0) {
    err("malformed_at_least", `${where}: \`at_least\` counts a family (\`${patternKey}\`) — a single anchor takes only \`at_least: 0\`, when it is there only sometimes`);
  }
  if (atLeast === 0 && !pattern && !text(line[ruleKey])) {
    err("malformed_at_least", `${where}: \`at_least: 0\` lets \`${literal ?? ""}\` be absent, and no \`${ruleKey}\` says when it is there`);
  }
  return literal || pattern || undefined;
}

// ── what a control calls, by state (round 37) ───────────────────────────────────────────────
//
// One button may call different operations: a form's «save» adds a record in one state and edits it
// in another. `calls` as a list is a chain, so the only way to say it was to describe one screen as
// two. Written as a map, `calls` says it state by state, in the names of `shown_when`; each value is
// what `calls` holds elsewhere — an id, a chain or null.

/** The operations one spelling of `calls` names, in call order: an id is a chain of one, null none. */
export function chainOf(calls: unknown): string[] {
  if (typeof calls === "string") return calls ? [calls] : [];
  return Array.isArray(calls) ? calls.filter((entry: unknown): entry is string => typeof entry === "string" && entry !== "") : [];
}

/** One chain a control runs: in which states — undefined when it is the same in every one. */
export interface CallGroup {
  chain: string[];
  states: string[] | undefined;
}

/** What a control calls, one entry per distinct chain: the states of a `calls` map that share one are one entry. */
export function callGroups(calls: unknown): CallGroup[] {
  if (!isMap(calls)) return [{ chain: chainOf(calls), states: undefined }];
  const groups = new Map<string, { chain: string[]; states: string[] }>();
  for (const [state, value] of Object.entries(calls)) {
    const chain = chainOf(value);
    const key = JSON.stringify(chain);
    const group = groups.get(key) ?? { chain, states: [] };
    group.states.push(state);
    groups.set(key, group);
  }
  return [...groups.values()];
}

/** How a finding names the states of a group: nothing when `calls` is written once for every state. */
export const inStates = (group: CallGroup): string => (group.states ? ` in [${group.states.join(", ")}]` : "");

/** What is wrong with one spelling of `calls` that is not a map, or undefined. `what` names it in the finding. */
function callsProblem(calls: unknown, what: string): string | undefined {
  if (calls === undefined || calls === null || typeof calls === "string") return undefined;
  if (!Array.isArray(calls)) return `${what} must be an operation id, a list of them in call order, or null`;
  if (calls.length < 2) return `a ${what} list names a chain of two or more operations — one is written as its id, none as null`;
  if (calls.some((entry: unknown) => typeof entry !== "string" || !entry)) return `every entry of ${what} must be an operation id`;
  return undefined;
}

/** What is wrong with a control's `calls`, each problem on its own; a map is read by the states of `shown_when`. */
function callsProblems(calls: unknown, shownWhen: unknown): string[] {
  if (!isMap(calls)) {
    const problem = callsProblem(calls, "`calls`");
    return problem === undefined ? [] : [problem];
  }
  const problems: string[] = [];
  const states = Object.keys(calls);
  if (states.length < 2) problems.push("a `calls` map names two or more states — a call that is the same in every state is written as itself");
  if (!Array.isArray(shownWhen)) {
    problems.push("a `calls` map is read by the states of `shown_when`, and the line has none");
  } else {
    for (const state of states) {
      if (!shownWhen.includes(state)) problems.push(`\`calls\` names the state \`${state}\`, which \`shown_when\` does not list`);
    }
    for (const state of shownWhen) {
      if (typeof state === "string" && !has(calls, state)) problems.push(`\`calls\` says nothing for the state \`${state}\` of \`shown_when\` — write it, even as null`);
    }
  }
  for (const [state, value] of Object.entries(calls)) {
    const problem = callsProblem(value, `\`calls.${state}\``);
    if (problem !== undefined) problems.push(problem);
  }
  return problems;
}

// ── the card names the screen that calls it (round 31) ──────────────────────────────────────
//
// A contract's `calls` names the operation a control runs; the operation's card names, in each
// `ui` interface, the screen it is called from and the control. Nothing compared the two until
// round 31: a pilot's backend author broke one card on purpose — its screen by a letter, and a
// control's name — to prove a check they were about to rely on, ran `validate` over the cards and
// the contracts together, and read no finding about either. Read from the contract's side,
// because the contract is where the owner says which control calls what: a card naming a screen
// no control calls is often right — a picture that loads by itself, a list read when the page
// opens — and was measured to be. `control` is read as prose, so a name the text gives another
// screen counts too (SPEC §7.5).
//
// Tools 1.7.1: a screen is held to the contract only when the card misspelt it. A second product
// named screens for a person in its cards (`Account`) and by component in its contracts
// (`AccountPage`) — another naming, not a mistake — and 1.7.0 gave 113 such warnings. A card's
// screen that is the contract's in another letter case, or two letters off or fewer, is the slip
// the check is for; a name further off is another naming, and nothing is compared.

const WORDISH = /[\p{L}\p{M}\p{N}_-]/u;

/** Letters added, dropped or changed to turn `a` into `b`, counted by code point. */
function editDistance(a: string, b: string): number {
  const x = [...a];
  const y = [...b];
  let row = Array.from({ length: y.length + 1 }, (_, j) => j);
  for (let i = 1; i <= x.length; i++) {
    const next = [i];
    for (let j = 1; j <= y.length; j++) {
      next[j] = Math.min(row[j]! + 1, next[j - 1]! + 1, row[j - 1]! + (x[i - 1] === y[j - 1] ? 0 : 1));
    }
    row = next;
  }
  return row[y.length]!;
}

/** The card's screen reads as a slip for the contract's: another letter case, or two letters off or fewer (tools 1.7.1). */
export function nearScreen(cardScreen: string, contractScreen: string): boolean {
  return editDistance(cardScreen.toLowerCase(), contractScreen.toLowerCase()) <= 2;
}

/** `anchor` stands in `prose` as a word of its own: no letter, mark, number, `-` or `_` touches it. */
export function namesAnchor(prose: string, anchor: string): boolean {
  if (!anchor) return false;
  for (let at = prose.indexOf(anchor); at !== -1; at = prose.indexOf(anchor, at + 1)) {
    // The code point on each side: two code units before the match end in the whole one.
    const before = [...prose.slice(Math.max(0, at - 2), at)].pop();
    const after = [...prose.slice(at + anchor.length, at + anchor.length + 2)][0];
    if (!(before !== undefined && WORDISH.test(before)) && !(after !== undefined && WORDISH.test(after))) return true;
  }
  return false;
}

/**
 * Does the card of `op`, which a contract's `control` on `screen` calls, describe that screen and
 * name that control? Only a card that describes screens at all — one `ui` interface or more — is
 * held to it: a card that has not reached its screens yet is behind, not wrong, and saying so on
 * every card would turn each contract's first run into a list of chores. A card that describes
 * other screens is held to it only when one of them reads as a slip for the contract's
 * (`nearScreen`); otherwise the two sides name screens differently and nothing is compared.
 * Returns the finding's code and its reason, or null.
 */
export function screenOfCard(card: Card, op: string, screen: string, control: string): { code: string; reason: string } | null {
  const shown = Object.entries(map(card["interfaces"])).filter(([, iface]) => map(iface)["transport"] === "ui");
  if (shown.length === 0) return null;
  const here = shown.filter(([, iface]) => text(map(iface)["screen"]) === screen);
  if (here.length === 0) {
    const near = [
      ...new Set(shown.map(([, iface]) => text(map(iface)["screen"])).filter((name): name is string => !!name && nearScreen(name, screen))),
    ];
    if (near.length === 0) return null;
    const which = `the screen${near.length > 1 ? "s" : ""} ${near.map((name) => `\`${name}\``).join(", ")}`;
    return { code: "form_screen_not_in_card", reason: `its card describes ${which}, and not \`${screen}\`` };
  }
  if (here.some(([, iface]) => namesAnchor(text(map(iface)["control"]) ?? "", control))) return null;
  const where = here.map(([name]) => `\`${name}\``).join(", ");
  return { code: "form_control_not_in_card", reason: `its card describes \`${screen}\` in ${where}, and no \`control\` there names \`${control}\`` };
}

/**
 * Validate one form contract's *meaning*. `knownForms` enables the cross-contract link warning
 * (`opens` pointing at a contract that is not in the validated set); pass null for a lone file.
 * `cardsById`, the cards of the run by id, adds the screen and control comparison of round 31.
 */
export function validateForm(
  fm: Card,
  filename = "",
  knownForms: Set<string> | null = null,
  knownCards: Set<string> | null = null,
  cardsById: Map<string, Card> | null = null,
): Finding[] {
  const out: Finding[] = [];
  const err = (code: string, detail: string) => out.push(new Finding(code, detail));
  const warn = (code: string, detail: string) => out.push(new Finding(code, detail, "warning"));

  for (const field of FORM_REQUIRED) {
    if (!(field in fm)) err("missing_required_field", `\`${field}\` is absent`);
  }
  // The typo gets its own name. Reported as an unknown key, `presnts` says what happened;
  // reported only as "presents is absent", it reads like an empty contract, not a broken one.
  for (const key of Object.keys(fm)) {
    if (!FORM_KEYS.has(key)) err("unknown_field", `\`${key}\` is not part of the form contract format`);
  }

  if (!absent(fm["id"]) && text(fm["id"]) === undefined) {
    err("malformed_form_id", "`id` is not text, so it is not <area>.<object>.<name>");
  }
  const formId: string = text(fm["id"]) ?? "";
  if (formId && !OPERATION_ID.test(formId)) {
    err("malformed_form_id", `\`${formId}\` is not <area>.<object>.<name>`);
  }

  // `maturity: designed` marks a contract written before its screen (issue #8) — two values,
  // not the card's six: a contract has no evidence axis beyond "does the screen render".
  const maturity = fm["maturity"];
  if (maturity !== undefined && !FORM_MATURITY.includes(maturity)) {
    err("invalid_enum_value", `maturity \`${maturity}\` is not one of ${FORM_MATURITY}`);
  }

  // `states:` maps screen states onto data states (issue #11). A map, keyed by screen state;
  // every entry names the data state it lives in.
  const stateMap = fm["states"];
  if (stateMap !== undefined) {
    if (!isMap(stateMap)) {
      err("malformed_states", "`states` must be a map of screen state → { data: <data state> }");
    } else {
      for (const [state, spec] of Object.entries<any>(stateMap)) {
        if (!isMap(spec)) {
          err("missing_required_field", `states.${state}: \`data\` is absent`);
          continue;
        }
        if (!text(spec["data"])) err("missing_required_field", `states.${state}: \`data\` is absent`);
        for (const key of Object.keys(spec)) {
          if (!STATE_KEYS.has(key)) err("unknown_field", `states.${state}: \`${key}\` is not part of a state line`);
        }
      }
    }
  }

  const presents = list(fm["presents"]);
  const seenFields = new Set<string>();
  for (const [index, element] of presents.entries()) {
    if (!isMap(element)) continue;
    if (!text(element["shows"])) err("missing_required_field", `presents[${index}]: \`shows\` is absent`);
    for (const key of Object.keys(element)) {
      if (!ELEMENT_KEYS.has(key)) err("unknown_field", `presents[${index}]: \`${key}\` is not part of an element line`);
    }
    const field = anchorOrFamily(element, "field", "field_pattern", "when_rule", `presents[${index}]`, err);
    // The words that say an element is there only sometimes belong to a line that lets it be absent;
    // without the floor the line still requires it in every state, and the two contradict.
    if ("when_rule" in element) {
      if (!text(element["when_rule"])) err("malformed_when_rule", `presents[${index}]: \`when_rule\` is empty or not text — it says in words when the element is there`);
      else if (text(element["field"]) && element["at_least"] !== 0) {
        err("malformed_when_rule", `presents[${index}]: \`when_rule\` says \`${element["field"]}\` is there only sometimes, and without \`at_least: 0\` the line requires it`);
      }
    }
    if (field) {
      if (seenFields.has(field)) err("duplicate_element", `\`${field}\` appears more than once in presents`);
      seenFields.add(field);
    }
  }

  const controls = list(fm["controls"]);
  const seenControls = new Set<string>();
  for (const [index, control] of controls.entries()) {
    if (!isMap(control)) continue;
    for (const key of Object.keys(control)) {
      if (!CONTROL_KEYS.has(key)) err("unknown_field", `controls[${index}]: \`${key}\` is not part of a control line`);
    }
    const name = anchorOrFamily(control, "control", "control_pattern", "shown_when_rule", `controls[${index}]`, err);
    if (name) {
      if (seenControls.has(name)) err("duplicate_control", `\`${name}\` appears more than once in controls`);
      seenControls.add(name);
    }
    const opens = text(control["opens"]);
    if (opens && knownForms !== null && !knownForms.has(opens)) {
      warn("undescribed_form", `control \`${name ?? ""}\` opens \`${opens}\`, which no contract in this set describes`);
    }
    // `calls` names the operation a control runs, or null for local behaviour — and since round 27
    // the chain it runs, in call order: a draft's «save as plan» renames it, then publishes it.
    // A list of one is a string wearing brackets (the round 18 reason for `from`); an empty list
    // says nothing that `null` would not; an entry that is not an id names no card at all.
    // Round 37: or a map of screen state → one of these, for a control that calls different
    // operations in different states.
    const calls = control["calls"];
    for (const problem of callsProblems(calls, control["shown_when"])) err("malformed_calls", `controls[${index}]: ${problem}`);
    // Round 29 (issue #13): with cards in the validated set, every operation `calls` names is looked
    // up among them — the `opens` ↔ contracts cross-check, one kind over. The typo is caught when
    // the contract is written, whether or not any screen renders it. `null` (no cards in the set,
    // a forms-only run in a frontend repository) switches it off.
    for (const group of knownCards !== null ? callGroups(calls) : []) {
      const { chain } = group;
      // Round 31: the card that is there describes this screen and names this control — a control
      // named as one anchor; a family (`control_pattern`) has no one name for a card to write.
      const screen = text(fm["screen"]);
      const literal = text(control["control"]);
      const compared = !!(screen && literal && cardsById);
      for (const [step, id] of chain.entries()) {
        const where = (chain.length > 1 ? ` (step ${step + 1} of ${chain.length})` : "") + inStates(group);
        if (!knownCards!.has(id)) {
          warn("form_calls_undescribed", `control \`${name ?? ""}\` calls \`${id}\`${where}, which no card in this set describes`);
          continue;
        }
        const card = compared ? cardsById!.get(id) : undefined;
        const found = card ? screenOfCard(card, id, screen!, literal!) : null;
        if (found) warn(found.code, `control \`${literal}\` calls \`${id}\`${where}: ${found.reason}`);
      }
    }
  }

  // ── groups ─────────────────────────────────────────────────────────────────────────────────
  // Grouping by purpose: headers, footers, tables, and which controls sit where. Array order IS
  // the group order. Membership is authored, not yet verified — the inventory records anchors
  // flat — but a group naming a member the contract itself does not declare is wrong today, by
  // the contract's own text, and needs no inventory to prove it.
  const members = new Set([...seenFields, ...seenControls]);
  const seenGroups = new Set<string>();
  const claimed = new Map<string, string>();
  for (const [index, group] of list(fm["groups"]).entries()) {
    if (!isMap(group)) continue;
    for (const required of ["group", "role", "contains"]) {
      if (absent(group[required])) err("missing_required_field", `groups[${index}]: \`${required}\` is absent`);
    }
    for (const key of Object.keys(group)) {
      if (!GROUP_KEYS.has(key)) err("unknown_field", `groups[${index}]: \`${key}\` is not part of a group line`);
    }
    const name = text(group["group"]);
    if (name) {
      if (seenGroups.has(name)) err("duplicate_group", `\`${name}\` appears more than once in groups`);
      seenGroups.add(name);
    }
    const role = group["role"];
    if (!absent(role) && !GROUP_ROLES.includes(role)) {
      err("invalid_enum_value", `groups[${index}]: role \`${role}\` is not one of ${GROUP_ROLES}`);
    }
    for (const member of list(group["contains"])) {
      if (typeof member !== "string") continue;
      if (!members.has(member)) {
        err("unknown_group_member", `group \`${name ?? ""}\` contains \`${member}\`, which no element or control declares`);
      }
      const already = claimed.get(member);
      if (already && already !== name) {
        err("element_in_two_groups", `\`${member}\` sits in \`${already}\` and \`${name ?? ""}\` — an element renders in one place`);
      }
      if (name) claimed.set(member, name);
    }
  }

  // One document both requiring and forbidding a control is not incompleteness — it is the
  // contract disagreeing with itself, and no amount of code can satisfy it.
  for (const [index, removed] of list(fm["removed"]).entries()) {
    if (!isMap(removed)) continue;
    if (!text(removed["control"])) err("missing_required_field", `removed[${index}]: \`control\` is absent`);
    for (const key of Object.keys(removed)) {
      if (!REMOVED_KEYS.has(key)) err("unknown_field", `removed[${index}]: \`${key}\` is not part of a removed line`);
    }
    const name = text(removed["control"]);
    if (name && seenControls.has(name)) {
      err("removed_also_required", `\`${name}\` is listed in controls and in removed — the contract both requires and forbids it`);
    }
  }

  return out;
}

// ── What the user reads (SPEC §5.7, round 28) ─────────────────────────────────────────────────
//
// A covers_outcomes value may carry context around the words the user reads — where the line
// appears, why, which code renders it — and those words go inside «…» or “…”. Round 28 measured
// authors who re-measured a screen and wrote that context into every refusal: each value became
// unique, and refusals sharing one status line stopped being reported. So the key compares the
// quoted words. It starts from the 1.2 key (trim + toLowerCase; case folding and NFC are
// functions of it), so every pair 1.2 reported is still reported. The Python twin is
// impl/python/validate.py `shown_key`; the two must agree.

/** «…» and “…” — the opener and its closer. */
const QUOTE_PAIRS = new Map([
  ["«", "»"],
  ["“", "”"],
]);
/** The same pairs, closer → opener. */
const QUOTE_OPENERS = new Map([...QUOTE_PAIRS].map(([opener, closer]) => [closer, opener]));
const LETTER_OR_NUMBER = /^[\p{L}\p{N}]$/u;
const MARK = /^\p{M}$/u;
const LETTER = /^\p{L}$/u;

/**
 * Full case folding, as Python's `str.casefold()`. JavaScript has none: lowercase, then send each
 * code point through upper case and back — `ß` → `ss`, `ς` → `σ`, `ﬁ` → `fi` — except the
 * dotless `ı`, which casefold keeps and the round trip would turn into `i`. Measured over every
 * code point with Python 3.14 (Unicode 16) and Node 26 (Unicode 17): the same equivalence on every
 * character both tables assign. An older Node, with an older ICU, may miss a newer case pair.
 */
function caseFold(text: string): string {
  return Array.from(text.toLowerCase(), (ch) => (ch === "ı" ? ch : ch.toUpperCase().toLowerCase())).join("");
}

/**
 * Every outermost «…» or “…” span, in order. Quotes pair as brackets do, each kind on its own: a
 * quote of the same kind nests and belongs to the outer span; a quote of the other kind inside a
 * span is plain text. A closer with no opener is ignored; an opener never closed opens nothing,
 * and the quotes after it are still read. One pass pairs every quote, a second takes the
 * outermost pairs — linear in the length. Walks code points, never UTF-16 units.
 */
export function quotedSpans(text: string): string[] {
  const chars = Array.from(text);
  const closerAt = new Map<number, number>(); // where each opener that is closed closes
  const openAt = new Map<string, number[]>([...QUOTE_PAIRS.keys()].map((opener) => [opener, []]));
  chars.forEach((ch, pos) => {
    if (QUOTE_PAIRS.has(ch)) {
      openAt.get(ch)!.push(pos);
    } else if (QUOTE_OPENERS.has(ch)) {
      const stack = openAt.get(QUOTE_OPENERS.get(ch)!)!;
      if (stack.length > 0) closerAt.set(stack.pop()!, pos); // a closer with no opener is ignored
    }
  });
  const spans: string[] = [];
  let i = 0;
  while (i < chars.length) {
    const end = closerAt.get(i); // an opener never closed is not in the map: it opens nothing
    if (end === undefined) {
      i += 1;
    } else {
      spans.push(chars.slice(i + 1, end).join(""));
      i = end + 1;
    }
  }
  return spans;
}

/**
 * Every code point that is not a letter, a mark or a number (category L, M or N) read as a space —
 * a vowel sign or an accent belongs to the word before it. A mark is a word character only when it
 * follows one (a letter, a number, or a mark already attached): a mark after a space, a glyph or
 * the start of the span reads as a space — the U+FE0F after an emoji that is a symbol, such as ⚠,
 * and a keycap after # or *. After a letter or a digit the U+FE0F stays in the word: ℹ (U+2139)
 * is a letter, and a keycap on a digit keeps both its marks.
 */
function shownWords(span: string): string[] {
  let attached = false; // the code point before was read as a word character
  return Array.from(span, (ch) => {
    attached = LETTER_OR_NUMBER.test(ch) || (MARK.test(ch) && attached);
    return attached ? ch : " ";
  })
    .join("")
    .split(" ")
    .filter((word) => word.length > 0);
}

/**
 * The key outcomes_indistinguishable groups by. The value is trimmed, case-folded and
 * NFC-normalised first — folding before NFC, in that order — so an accent typed as a separate mark
 * after its letter reads as the composed letter (SPEC §5.7 names the few sequences that do not).
 * Then the kept quoted spans as a set — a span is kept when it has two words or more of at least
 * two letters (marks and numbers do not count), so a glyph or a single word, such as «!» or «OK»,
 * is not a message. With no span kept, the whole value, trimmed, case-folded and NFC-normalised
 * (1.2 lowercased; folding and normalising only add matches). A set of spans never equals a whole
 * value: the two keys are tagged apart.
 */
export function shownKey(value: string): string {
  const folded = caseFold(value.trim()).normalize("NFC");
  const kept = new Set<string>();
  for (const span of quotedSpans(folded)) {
    const words = shownWords(span);
    const longWords = words.filter((word) => Array.from(word).filter((ch) => LETTER.test(ch)).length >= 2);
    if (longWords.length >= 2) kept.add(words.join(" "));
  }
  return kept.size > 0 ? `quoted\u0000${[...kept].sort().join("\u0000")}` : `whole\u0000${folded}`;
}

// ── The line and its place, written apart (SPEC §5.7, round 30) ───────────────────────────────
//
// Round 30 measured a pilot catalogue whose values tell a whole screen story — what flickers,
// what is reread, which footer comes back — with the one line that differs quoted among the
// buttons and statuses. Quoting the context joined some refusals and split others; the pair says
// which line it is. `shows` is compared, `where` is not: the same words in two places tell the
// user the same thing, and a place has more spellings than a line.

const PAIR_KEYS = new Set(["shows", "where", "note"]);

// Round 35 measured a pilot catalogue of 114 cards: of 180 outcomes in 53 groups, 69 were called
// unreachable from their screen in prose, and 12 groups held no two outcomes a user could reach —
// warnings about nothing anyone can see. `unreachable` says so in a field, with the reason; such an
// outcome is compared with nothing. `shows` and `where` may stay, for the reader, and are not
// compared. The same round gave a screen a way to say that outcomes it shows alike are shown alike
// on purpose: `same_line` beside `covers_outcomes`, each entry naming one whole group and why.
// Both are counted on the summary, so what a card silenced is a number and not prose.
const UNREACHABLE_KEYS = new Set(["unreachable", "shows", "where", "note"]);
const SAME_LINE_KEYS = new Set(["outcomes", "reason"]);

// Round 36 measured the same catalogue's 23 outcomes written as null, "not shown": 10 said in
// prose why the screen stays silent — the client swallows the refusal, or there is nothing to
// show — and 3 of those waited for a decision on what to show. Null had to carry both. `silent`
// holds the reason for a silence that is decided; beside it a pair keeps only `note`, since a
// screen that shows nothing has no line and no place for one. A silence nobody has decided stays
// null, and its warning is what remembers the question.
const SILENT_KEYS = new Set(["silent", "note"]);

// Round 37, from a desktop application's cards: an outcome came, and the status line went on saying
// what it had said before the press. The card could write null, which says the screen shows nothing,
// or quote the line, which says the user reads it; neither says that it was there already. The screen
// before the press is one for every outcome, so `before` stands on the interface, beside the map.

/** What cards declared on purpose, counted across a run (rounds 35 and 36): the summary prints them. */
export interface Declared {
  unreachable: number;
  shownAlike: number;
  silent: number;
}

const declaresUnreachable = (value: unknown): value is Record<string, any> => isMap(value) && has(value, "unreachable");
const declaresSilent = (value: unknown): value is Record<string, any> => isMap(value) && has(value, "silent");

/**
 * One line of a pair: rules 1 and 3, with no floor — `shows` is the line by declaration, and
 * the floor exists only to tell a message from a button quoted beside it. A line with no word
 * left, such as a lone ✓, is compared as rule 1 leaves it.
 */
function lineKey(shows: string): string {
  const folded = caseFold(shows.trim()).normalize("NFC");
  const words = shownWords(folded);
  return words.length > 0 ? words.join(" ") : folded;
}

/**
 * What is wrong with a covers_outcomes value that is not text or null, or undefined when it is a
 * pair {shows, where, note?} or a list of two or more of them.
 */
function pairProblem(value: unknown): string | undefined {
  if (declaresUnreachable(value)) {
    const extra = Object.keys(value).find((key) => !UNREACHABLE_KEYS.has(key));
    if (extra !== undefined) {
      return `declares \`unreachable\` beside \`${extra}\` — beside the reason a pair may keep \`shows\`, \`where\` and \`note\``;
    }
    if (!text(value.unreachable)) return "has an `unreachable` that is empty or not text — the reason is what the field records";
    for (const key of ["shows", "where", "note"]) {
      if (has(value, key) && !text(value[key])) return `declares \`unreachable\` with a \`${key}\` that is empty or not text`;
    }
    return undefined;
  }
  if (declaresSilent(value)) {
    const extra = Object.keys(value).find((key) => !SILENT_KEYS.has(key));
    if (extra !== undefined) {
      return `declares \`silent\` beside \`${extra}\` — beside the reason a pair may keep only \`note\`: a screen that shows nothing has no line to quote`;
    }
    if (!text(value.silent)) return "has a `silent` that is empty or not text — the reason is what the field records";
    if (has(value, "note") && !text(value.note)) return "declares `silent` with a `note` that is empty or not text";
    return undefined;
  }
  const pairs = Array.isArray(value) ? value : [value];
  if (!Array.isArray(value) && !isMap(value)) {
    return "is written as neither text, null, a pair {shows, where} nor a list of pairs";
  }
  if (Array.isArray(value) && value.length < 2) {
    return "is a list of fewer than two pairs — one line is written as the pair itself";
  }
  for (const pair of pairs) {
    if (!isMap(pair)) return "is a list with an entry that is not a pair {shows, where}";
    if (has(pair, "unreachable")) {
      return "has `unreachable` on one of its lines — an outcome the screen cannot reach is one pair, not a line of a list";
    }
    if (has(pair, "silent")) {
      return "has `silent` on one of its lines — an outcome the screen stays silent about is one pair, not a line of a list";
    }
    const problem = lineProblem(pair);
    if (problem !== undefined) return problem;
  }
  return undefined;
}

/** What is wrong with one pair {shows, where, note?}, or undefined. */
function lineProblem(pair: Record<string, any>): string | undefined {
  const extra = Object.keys(pair).find((key) => !PAIR_KEYS.has(key));
  if (extra !== undefined) return `has a pair with \`${extra}\` — a pair holds \`shows\`, \`where\` and \`note\``;
  for (const key of ["shows", "where"]) {
    if (!text(pair[key])) return `has a pair whose \`${key}\` is missing, empty or not text`;
  }
  if (has(pair, "note") && !text(pair.note)) return "has a pair whose `note` is empty or not text";
  return undefined;
}

/** What is wrong with an interface's `before` (round 37), or undefined: a pair, or a list of two or more. */
function beforeProblem(value: unknown): string | undefined {
  if (!Array.isArray(value) && !isMap(value)) return "is written as neither a pair {shows, where} nor a list of pairs";
  if (Array.isArray(value) && value.length < 2) return "is a list of fewer than two pairs — one line is written as the pair itself";
  for (const pair of Array.isArray(value) ? value : [value]) {
    if (!isMap(pair)) return "is a list with an entry that is not a pair {shows, where}";
    const problem = lineProblem(pair);
    if (problem !== undefined) return problem;
  }
  return undefined;
}

/**
 * The key outcomes_indistinguishable groups a pair, or a list of pairs, by: the set of its lines,
 * beside the quoted spans of a text value — a pair and a text value that quotes that line alone
 * compare equal, so a screen half rewritten into pairs still reports its shared lines.
 */
function pairsKey(value: Record<string, any> | Record<string, any>[]): string {
  const pairs = Array.isArray(value) ? value : [value];
  const lines = new Set(pairs.map((pair) => lineKey(pair.shows as string)));
  return `quoted\u0000${[...lines].sort().join("\u0000")}`;
}

/** The lines a key was made of: those of a pair, or the kept quoted spans of a text; none for a whole value. */
function linesOf(key: string): string[] {
  const [kind, ...lines] = key.split("\u0000");
  return kind === "quoted" ? lines : [];
}

/**
 * The groups an interface declares shown alike on purpose (round 35), each entry the names of one
 * whole group, and what is wrong with the entries that cannot be read. An entry that names an
 * outcome the map does not show — null, unreachable, absent — names no group, so it is malformed;
 * so is an outcome named in two entries, since an outcome sits in one group.
 */
function readSameLine(value: unknown, covers: Record<string, any>): { entries: string[][]; problems: string[] } {
  const entries: string[][] = [];
  const problems: string[] = [];
  if (!Array.isArray(value) || value.length === 0) {
    return { entries, problems: ["`same_line` is written as something other than a list of {outcomes, reason}"] };
  }
  const named = new Set<string>();
  for (const entry of value) {
    const problem = sameLineProblem(entry, covers, named);
    if (problem !== undefined) {
      problems.push(problem);
      continue;
    }
    const ids = (entry.outcomes as string[]).slice();
    for (const id of ids) named.add(id);
    entries.push(ids);
  }
  return { entries, problems };
}

function sameLineProblem(entry: unknown, covers: Record<string, any>, named: Set<string>): string | undefined {
  if (!isMap(entry)) return "`same_line` has an entry that is not {outcomes, reason}";
  const extra = Object.keys(entry).find((key) => !SAME_LINE_KEYS.has(key));
  if (extra !== undefined) return `\`same_line\` has an entry with \`${extra}\` — an entry holds \`outcomes\` and \`reason\``;
  const ids = entry.outcomes;
  if (!Array.isArray(ids) || ids.length < 2 || !ids.every((id) => text(id))) {
    return "`same_line` has an entry whose `outcomes` is not a list of two or more outcome names";
  }
  if (!text(entry.reason)) return "`same_line` has an entry whose `reason` is missing, empty or not text — the reason is what the entry records";
  const seen = new Set<string>();
  for (const id of ids as string[]) {
    if (seen.has(id)) return `\`same_line\` names \`${id}\` twice in one entry`;
    seen.add(id);
    if (!has(covers, id)) return `\`same_line\` names \`${id}\`, which covers_outcomes does not hold`;
    const shown = covers[id];
    if (shown === null || declaresUnreachable(shown) || declaresSilent(shown)) {
      return `\`same_line\` names \`${id}\`, which this screen does not show — only outcomes it shows can be shown alike`;
    }
    if (named.has(id)) return `\`same_line\` names \`${id}\` in two entries — an outcome is in one group`;
  }
  return undefined;
}

/** What `step_unproven` says of a card's steps, one or several; `check` says it in the same words. */
export function unprovenSteps(steps: string[]): string {
  const named = steps.map((sid) => `\`${sid}\``).join(", ");
  return steps.length > 1 ? `steps ${named} have no test and no declared gap` : `step ${named} has no test and no declared gap`;
}

/**
 * Validate one card's *meaning*. `knownIds` enables the cross-card reference warnings; pass null
 * when validating a card on its own, so that pointing at a card outside the set is not reported
 * as if it were missing.
 */
export function validate(
  fm: Card,
  filename = "",
  knownIds: Set<string> | null = null,
  tally: Declared | null = null,
): Finding[] {
  const out: Finding[] = [];
  const err = (code: string, detail: string) => out.push(new Finding(code, detail));
  const warn = (code: string, detail: string) => out.push(new Finding(code, detail, "warning"));

  for (const field of REQUIRED) {
    if (!(field in fm)) err("missing_required_field", `\`${field}\` is absent`);
  }

  // An id written as something other than text is still a malformed id (1.4.4). Read in its type
  // since 1.4.3, `id: 1` became absent to the rules and, without the schema layer, nothing said a
  // word about it; up to 1.4.2 it was reported here.
  if (!absent(fm["id"]) && text(fm["id"]) === undefined) {
    err("malformed_operation_id", "`id` is not text, so it is not <area>.<object>.<action>");
  }
  const cardId: string = text(fm["id"]) ?? "";
  if (cardId && !OPERATION_ID.test(cardId)) {
    err("malformed_operation_id", `\`${cardId}\` is not <area>.<object>.<action>`);
  }
  if (filename && cardId && basename(filename).replace(/\.md$/, "") !== `${cardId}.op`) {
    warn("filename_mismatch", `file name does not match id \`${cardId}\``);
  }

  if (!("scenario" in fm) && !("serves_step" in fm)) {
    err("no_owner", "neither `scenario` nor `serves_step` is present");
  }

  const maturity: string | undefined = fm["maturity"];
  if (maturity !== undefined && !MATURITY.includes(maturity)) {
    err("invalid_enum_value", `maturity \`${maturity}\` is not one of ${MATURITY}`);
  }

  // `data_transition.from` may be a SET (round 18): an operation that departs from any of several
  // states — resume from finished | partial | abandoned. Measured on a live service, where the only
  // honest alternative was `from: any`, which switches the shown_when rule off. One state is written
  // as a string; a one-element set is that string wearing brackets.
  const fromValue = map(fm["data_transition"]).from;
  if (Array.isArray(fromValue)) {
    if (fromValue.length < 2) err("malformed_transition", "`data_transition.from` as a set needs at least two states — one state is written as a string");
    if (new Set(fromValue.map(String)).size !== fromValue.length) err("malformed_transition", "`data_transition.from` lists the same state twice");
  }

  // ── steps ──────────────────────────────────────────────────────────────────────────────────
  const steps = list(fm["steps"]);
  const stepIds = new Set<string>();
  for (const step of steps) {
    const sid: string = text(map(step).id) ?? "";
    if (!STEP_ID.test(sid)) err("malformed_step_id", `\`${sid}\` is not s<N>-<name>`);
    else if (stepIds.has(sid)) err("duplicate_step_id", `\`${sid}\` appears more than once`);
    stepIds.add(sid);
  }

  // ── maturity vs evidence ───────────────────────────────────────────────────────────────────
  const evidence = map(fm["maturity_evidence"]);
  const tests = list(fm["tests"]);
  if (typeof maturity === "string" && has(EVIDENCE_FOR, maturity)) {
    // Every level implies the ones below it.
    for (const level of ["implemented", "tested", "in_production"]) {
      if (MATURITY.indexOf(maturity) >= MATURITY.indexOf(level)) {
        const key = EVIDENCE_FOR[level]!;
        if (!(key in evidence)) {
          err("maturity_without_evidence", `\`${maturity}\` claimed without \`maturity_evidence.${key}\``);
        }
      }
    }
  }
  if (maturity && ["tested", "in_production"].includes(maturity) && tests.length === 0) {
    err("maturity_without_tests", `\`${maturity}\` claimed with an empty \`tests[]\``);
  }
  // `maturity_evidence.tested` is advisory prose — but when it opens with a number, the number is a
  // claim, and it rots by hand: cards keep "5 tests" after the sixth was cited, or after one was
  // dropped. The format's own example library was clean when this arrived; the product's cards had been kept in step by hand three times in one day.
  const testedProse = evidence["tested"];
  const testedMatch =
    typeof testedProse === "number" ? [null, String(testedProse)] : typeof testedProse === "string" ? /^\s*(\d+)/.exec(testedProse) : null;
  if (testedMatch && Number(testedMatch[1]) !== tests.length) {
    warn("tested_count_mismatch", `maturity_evidence.tested says ${testedMatch[1]}, tests[] lists ${tests.length} — the count went stale`);
  }

  // ── concurrency ────────────────────────────────────────────────────────────────────────────
  const concurrency = map(fm["concurrency"]);
  const mode = concurrency["mode"] as string | undefined;
  if (mode !== undefined && !CONCURRENCY_MODES.includes(mode)) {
    err("invalid_enum_value", `concurrency.mode \`${mode}\` is not one of ${CONCURRENCY_MODES}`);
  }
  if (text(mode) && mode !== "etag_required" && !text(concurrency["rationale"])) {
    err("relaxation_without_rationale", `mode \`${mode}\` weakens protection without a rationale`);
  }
  if (mode === "idempotency_by_formula" && !text(concurrency["formula"])) {
    err("missing_required_field", "idempotency_by_formula without `formula`");
  }
  // Round 24, from the first card a pilot's backend role wrote unaided: a soft delete that reads
  // no If-Match between two neighbours that require one, with nothing in the code to say why.
  // `none_by_design` asserts an intent nobody measured; this mode records the absence and keeps
  // it in every run's output until someone explains it or adds a precondition.
  if (mode === "none_unexplained") {
    warn(
      "concurrency_unexplained",
      "concurrency.mode is `none_unexplained` — no precondition is read and the code gives no reason; a measured absence, kept visible until it is explained (`none_by_design`) or closed (an `etag_*` mode)",
    );
  }

  // ── interfaces ─────────────────────────────────────────────────────────────────────────────
  const interfaces = map(fm["interfaces"]);
  if (Object.keys(interfaces).length === 0) {
    err("missing_required_field", "at least one interface is required");
  }
  for (const [name, iface] of Object.entries(interfaces)) {
    const transport = map(iface).transport;
    if (absent(transport)) err("missing_transport", `interface \`${name}\` does not declare a transport`);
    else if (!TRANSPORTS.includes(transport)) {
      err("invalid_enum_value", `interface \`${name}\`: transport \`${transport}\` is unknown`);
    }
    for (const ref of list(map(iface).covers_steps)) {
      if (typeof ref !== "string") continue;
      if (!stepIds.has(ref)) err("unknown_step_reference", `interface \`${name}\` covers unknown step \`${ref}\``);
    }
  }

  // ── tests ──────────────────────────────────────────────────────────────────────────────────
  const covered = new Set<string>();
  for (const test of tests.map(map)) {
    const id = text(test.id) ?? "";
    const refs: unknown[] = Array.isArray(test.covers) ? test.covers : [test.covers];
    for (const ref of refs) {
      if (typeof ref !== "string") continue;
      if (!stepIds.has(ref)) err("unknown_step_reference", `test \`${id}\` covers unknown step \`${ref}\``);
      covered.add(ref);
    }
    if (test.level !== undefined && !TEST_LEVELS.includes(test.level)) {
      err("invalid_enum_value", `test \`${id}\`: level \`${test.level}\` is unknown`);
    }
  }

  const gapEntries = list(fm["coverage_gaps"]).filter(isMap);
  const gaps = new Set<string>(gapEntries.map((gap) => gap.step).filter((step) => typeof step === "string"));
  for (const gap of gaps) {
    if (!stepIds.has(gap)) err("unknown_step_reference", `coverage_gaps names unknown step \`${gap}\``);
  }
  for (const entry of gapEntries) {
    const kind = entry.kind;
    if (kind !== undefined && !GAP_KINDS.includes(kind)) {
      err("invalid_enum_value", `coverage_gaps \`${text(entry.step) ?? ""}\`: kind \`${kind}\` is not one of ${GAP_KINDS}`);
    }
  }

  // ── a variant of another operation (§5.2e) ────────────────────────────────────────────────
  //
  // Only what the card itself can show: the inherited steps are its own listed steps, and the
  // shared code is its own evidence. Whether the original agrees is check 2's question.
  const inheritedSteps = new Set<string>();
  const variant = fm["variant_of"];
  if (isMap(variant)) {
    for (const sid of list(variant.inherits)) {
      if (typeof sid !== "string") continue;
      if (!stepIds.has(sid)) {
        err("variant_inherits_unlisted_step", `\`variant_of.inherits\` names \`${sid}\`, which is not one of this card's steps — a variant lists every step it runs`);
      }
      inheritedSteps.add(sid);
    }
    if (evidence["implemented"] !== undefined && typeof variant.shared === "string") {
      const own = (Array.isArray(evidence["implemented"]) ? evidence["implemented"] : [evidence["implemented"]])
        .filter((item: unknown): item is string => typeof item === "string")
        .flatMap((item) => item.split("+"))
        .map((part: string) => part.trim().replace(/:\d+$/, ""));
      const shared = variant.shared.trim().replace(/:\d+$/, "");
      if (!own.includes(shared)) {
        err("variant_shared_not_implemented", `\`variant_of.shared\` \`${shared}\` is not in this card's \`maturity_evidence.implemented\``);
      }
    }
  }

  // ── a step where the call can end early (§5.3, round 32) ────────────────────────────────────
  //
  // The list of steps is the order of the usual path. A step with `short_circuit` says the call
  // may end there: on that path only the later steps named in `runs_again` run, every other later
  // step does not. The card cannot show which steps the code skips — only that what it says is
  // about its own later steps, and that a request part the short path does not bind is answered for.
  for (const [index, step] of steps.entries()) {
    const fields = map(step);
    if (!("short_circuit" in fields)) continue;
    const sid: string = text(fields.id) ?? "";
    const short = fields.short_circuit;
    if (!isMap(short)) {
      err("short_circuit_malformed", `step \`${sid}\`: \`short_circuit\` is not a map of \`when\`, \`returns\` and the later steps that still run`);
      continue;
    }
    for (const key of ["when", "returns"]) {
      if (!text(short[key])) {
        err("short_circuit_malformed", `step \`${sid}\`: \`short_circuit.${key}\` is absent — a short path says when it is taken and what it answers`);
      }
    }
    for (const key of ["runs_again", "binds", "unbound"]) {
      if (key in short && !Array.isArray(short[key])) {
        err("short_circuit_malformed", `step \`${sid}\`: \`short_circuit.${key}\` is not a list`);
      }
    }
    const later = new Set<string>(steps.slice(index + 1).map((next) => text(map(next).id) ?? ""));
    for (const again of list(short.runs_again)) {
      if (typeof again !== "string") continue;
      if (!stepIds.has(again)) {
        err("short_circuit_unknown_step", `step \`${sid}\`: \`short_circuit.runs_again\` names \`${again}\`, which is not one of this card's steps`);
      } else if (!later.has(again)) {
        err("short_circuit_step_not_after", `step \`${sid}\`: \`short_circuit.runs_again\` names \`${again}\`, which does not stand after it — on the short path only later steps can run`);
      }
    }
    const unbound = list(short.unbound).filter((part): part is string => typeof part === "string");
    if (unbound.length > 0 && !text(short.on_unbound)) {
      warn(
        "guard_bypassable",
        `step \`${sid}\`: the short path does not bind ${unbound.map((part) => `\`${part}\``).join(", ")}, and \`on_unbound\` does not say what a call that differs there receives — a guard that reads it is answered with another call's response`,
      );
    }
  }

  // One finding for the card, its steps named in it (round 37): 97 steps of 24 cards written ahead of
  // their tests printed 97 lines, and the 11 about what the user reads stood among them.
  const unproven = [...stepIds].filter((sid) => !covered.has(sid) && !gaps.has(sid) && !inheritedSteps.has(sid));
  if (unproven.length > 0) warn("step_unproven", unprovenSteps(unproven));

  // ── outcomes, continuation, parameters ─────────────────────────────────────────────────────
  //
  // Three rules that need nothing but the card itself. Each one exists because the field it
  // guards is otherwise a claim nobody can be wrong about — and a claim nobody can be wrong
  // about is a claim nobody maintains.
  const outcomes = list(fm["outcomes"]).map(map);
  const outcomeIds = new Set<string>(outcomes.map((o) => o.id).filter((id) => typeof id === "string"));
  const stepLines = steps.map(map);
  const violation = (step: Record<string, any>) => map(step.on_violation);

  for (const [name, iface] of Object.entries<any>(interfaces)) {
    const declared = list(map(iface).responses).filter((code) => status(code) !== undefined);
    if (declared.length === 0) continue; // the field is optional; absent is not a claim

    const returned = new Map<number, string>();
    for (const step of stepLines) {
      const code = status(violation(step).http);
      if (code !== undefined) returned.set(code, `step \`${text(step.id) ?? ""}\``);
    }
    for (const outcome of outcomes) {
      const code = status(outcome.http);
      if (code !== undefined) returned.set(code, `outcome \`${text(outcome.id) ?? ""}\``);
    }
    for (const [code, who] of returned) {
      if (!declared.includes(code)) {
        err("undeclared_response", `interface \`${name}\`: ${who} returns ${code}, absent from \`responses\``);
      }
    }
  }

  // A violated step that answers with success is either a typo or not a violation at all. The
  // second case is real: a bulk operation reports per-item failures inside a 200, and the whole
  // shape of `steps[]` — violated, therefore stopped, therefore an error code — does not fit it.
  // A warning, not an error, because the honest bulk card would otherwise be unwritable.
  const perItem = fm["per_item"];
  for (const step of stepLines) {
    const code = status(violation(step).http);
    const sid = text(step.id) ?? "";
    if (code !== undefined && code >= 200 && code < 300) {
      if (isMap(perItem)) {
        // With `per_item` declared there is a true place to write this, so writing it falsely
        // is a mistake rather than a shortage of vocabulary.
        err(
          "per_item_failure_as_violation",
          `step \`${sid}\` answers ${code}; this card declares \`per_item\`, so a per-item failure belongs there and carries no status`,
        );
      } else {
        warn(
          "violation_with_success_status",
          `step \`${sid}\` is violated yet answers ${code} — either a typo, or this is a per-item failure and belongs in \`per_item\``,
        );
      }
    }
  }

  // `after` may name an outcome or a job state. Axis F was designed with one example in hand —
  // an operation answering immediately and suspending on an outcome — and the rule was fitted to
  // it. A request thread suspends on `done`, a *job state*, and waits there for a person. The
  // axis survived that; its check did not.
  const continuation = fm["continuation"];
  if (isMap(continuation)) {
    const jobStates = list(map(fm["async_execution"]).job_states);
    const after = text(continuation.after) ?? "";
    if (!outcomeIds.has(after) && !jobStates.includes(after)) {
      err(
        "continuation_without_outcome",
        `\`continuation.after\` names \`${after}\`, which is neither a declared outcome nor a job state`,
      );
    }
  }

  // ── covers_outcomes ────────────────────────────────────────────────────────────────────────
  //
  // Round 10, from tracing one real button: of the four outcomes the server declares, the screen
  // showed two and swallowed two in a bodyless catch — a rollback indistinguishable from success.
  // The card had no way to say it. This map is that way. The rule is deliberately asymmetric:
  // once the map exists, a MISSING outcome is an error, while an outcome explicitly mapped to
  // null is only a warning. The field forbids silent gaps, not honest ones.
  //
  // The vocabulary is what THIS INVOCATION can end with — not everything the record will ever
  // be. Round 11 met the second card the rule had ever seen and demanded that a *create* screen
  // display `checking`, `executing`, `done`, `rejected`, `failed`, `archived`: job states the
  // call never returns, reached later and watched through `observe_via` — a different operation
  // with a screen of its own. Job states stayed in the vocabulary from the continuation rule,
  // which asks a genuinely different question. Six errors, all false, on the first honest card.
  const outcomeVocabulary = new Map<string, string>();
  for (const outcome of outcomes) {
    const id = text(outcome.id);
    if (id) outcomeVocabulary.set(id, "outcomes");
  }
  const transition = fm["data_transition"];
  if (isMap(transition)) {
    const targets: unknown[] = Array.isArray(transition.to) ? transition.to : [transition.to];
    for (const target of targets) {
      if (text(target)) outcomeVocabulary.set(target as string, "data_transition.to");
    }
  }
  for (const step of stepLines) {
    const error = text(violation(step).error);
    if (error) outcomeVocabulary.set(error, `step \`${text(step.id) ?? ""}\``);
  }
  // Per-item failures belong here and job states do not, and the line between them is not taste.
  // A per-item failure arrives in THIS call's response — the user is looking at the screen when
  // it happens. A job state is the record's later life, watched through `observe_via`. Round 11
  // measured a bulk screen that discards the response body entirely: ten items selected, three
  // rejected inside a 200, and the page says nothing at all. Without these in the vocabulary the
  // card had no way to admit it, which is the one thing this field exists to prevent.
  for (const failure of list(map(perItem).failures)) {
    const code = text(map(failure).code);
    if (code) outcomeVocabulary.set(code, "per_item failure");
  }
  // Round 23 wrote two read cards whose screens could describe every refusal and not the one
  // ending the user came for. A read has no `data_transition.to`, and with a single ending it has
  // no `outcomes[]` either — the list exists only for endings that differ in shape — so the
  // vocabulary held the failures and nothing else, and "the panel shows the plan" went into
  // `note`, where nothing checks it. `ok` is the name of that default success. It is in the
  // vocabulary exactly when the operation names no success of its own; beside named successes it
  // is the residue of a template, and the map must say which named ending the user sees.
  const namedSuccesses = [...outcomeVocabulary]
    .filter(([, where]) => where === "outcomes" || where === "data_transition.to")
    .map(([id]) => id);
  const hasDefaultSuccess = namedSuccesses.length === 0;
  for (const [name, iface] of Object.entries<any>(interfaces)) {
    const covers = map(iface).covers_outcomes;
    if (!isMap(covers)) {
      if (has(map(iface), "same_line")) {
        err("malformed_same_line", `interface \`${name}\`: \`same_line\` names outcomes, and the interface has no covers_outcomes map to name them from`);
      }
      if (has(map(iface), "before")) {
        err("malformed_before", `interface \`${name}\`: \`before\` is what the screen shows before the press, and the interface has no covers_outcomes map to compare it with`);
      }
      continue;
    }
    for (const [id, shown] of Object.entries<any>(covers)) {
      if (shown === null || typeof shown === "string") continue;
      const problem = pairProblem(shown);
      if (problem !== undefined) err("malformed_outcome_pair", `interface \`${name}\`: outcome \`${id}\` ${problem}`);
      else if (declaresUnreachable(shown) && tally) tally.unreachable += 1;
      else if (declaresSilent(shown) && tally) tally.silent += 1;
    }
    for (const key of Object.keys(covers)) {
      if (key === "ok") {
        if (!hasDefaultSuccess) {
          err(
            "ok_reserved",
            `interface \`${name}\`: \`ok\` is reserved for the default success, and this operation names its successes: ${namedSuccesses.map((i) => `\`${i}\``).join(", ")} — write those instead`,
          );
        }
        continue;
      }
      if (!outcomeVocabulary.has(key)) {
        err(
          "covers_unknown_outcome",
          `interface \`${name}\`: covers_outcomes names \`${key}\`, which no outcome, transition target, or violation declares`,
        );
      }
    }
    for (const [id, where] of outcomeVocabulary) {
      if (!has(covers, id)) {
        err(
          "outcome_not_covered",
          `interface \`${name}\`: outcome \`${id}\` (${where}) is absent from covers_outcomes — write it, even as null`,
        );
      } else if (covers[id] === null) {
        warn("outcome_unshown", `interface \`${name}\`: outcome \`${id}\` is declared not shown to the user`);
      }
    }
    // A warning, not an error: cards written before round 23 had no way to name the success,
    // and a gate must not turn red on them for a word that did not exist when they were written.
    if (hasDefaultSuccess) {
      if (!has(covers, "ok")) {
        warn(
          "default_success_uncovered",
          `interface \`${name}\`: the default success has no line in covers_outcomes — write \`ok:\`, even as null`,
        );
      } else if (covers["ok"] === null) {
        warn("outcome_unshown", `interface \`${name}\`: outcome \`ok\` is declared not shown to the user`);
      }
    }

    // Shown, but shown as the same thing. Between "the user sees it" and "the user sees nothing"
    // sits the state nobody notices: two different endings wearing one sentence. Measured on a
    // real screen — 401 and 403 both surfaced as «Не удалось выполнить действие. Попробуйте ещё
    // раз.», so the one user who must give consent is told to retry, and retrying can never work.
    // A warning: collapsing outcomes is sometimes a deliberate choice, and the card is the place
    // where that choice stops being invisible. Round 28: the words compared are the quoted ones,
    // not the whole value (shownKey). Round 30: a pair is compared by its lines (pairsKey); a
    // malformed one is reported above and compared with nothing. Round 35: an outcome declared
    // unreachable is compared with nothing, and a group `same_line` names whole is accepted and
    // counted; a group that grew or split is reported again, and so is the entry that named it.
    // Round 36: an outcome the screen stays silent about shows no line and is compared with nothing.
    // Round 37: what the screen already showed before the press, when the interface says so. An
    // outcome whose every line was there is no news to the user, whatever it means on the server.
    const already = new Set<string>();
    if (has(map(iface), "before")) {
      const before = map(iface).before;
      const problem = beforeProblem(before);
      if (problem !== undefined) err("malformed_before", `interface \`${name}\`: \`before\` ${problem}`);
      else for (const line of linesOf(pairsKey(before))) already.add(line);
    }
    const byText = new Map<string, string[]>();
    for (const [id, shown] of Object.entries<any>(covers)) {
      let key: string;
      if (typeof shown === "string") key = shownKey(shown);
      else if (shown !== null && !declaresUnreachable(shown) && !declaresSilent(shown) && pairProblem(shown) === undefined) key = pairsKey(shown);
      else continue;
      byText.set(key, [...(byText.get(key) ?? []), id]);
      const lines = linesOf(key);
      if (lines.length > 0 && lines.every((line) => already.has(line))) {
        warn("outcome_unchanged", `interface \`${name}\`: outcome \`${id}\` shows only what the screen already showed before the press — the user cannot tell that anything happened`);
      }
    }
    const sameLine = has(map(iface), "same_line") ? readSameLine(map(iface).same_line, covers) : { entries: [], problems: [] };
    for (const problem of sameLine.problems) err("malformed_same_line", `interface \`${name}\`: ${problem}`);
    const accepted = new Set<number>();
    for (const [, ids] of byText) {
      if (ids.length < 2) continue;
      const entry = sameLine.entries.findIndex((names) => names.length === ids.length && names.every((id) => ids.includes(id)));
      if (entry >= 0) {
        accepted.add(entry);
        if (tally) tally.shownAlike += 1;
        continue;
      }
      warn(
        "outcomes_indistinguishable",
        `interface \`${name}\`: outcomes ${ids.map((i) => `\`${i}\``).join(", ")} are shown identically — the user cannot tell them apart`,
      );
    }
    sameLine.entries.forEach((names, index) => {
      if (accepted.has(index)) return;
      warn(
        "same_line_unmatched",
        `interface \`${name}\`: same_line names ${names.map((i) => `\`${i}\``).join(", ")}, which are not one group shown alike — the group it accepted has grown, split or gone`,
      );
    });
  }

  for (const [name, iface] of Object.entries<any>(interfaces)) {
    for (const parameter of list(map(iface).parameters).map(map)) {
      const pname = text(parameter.name);
      if (parameter.handling !== "decorative" || pname === undefined) continue;
      const path = text(map(iface).path) ?? "";
      if (!path.includes(`{${pname}}`)) {
        err(
          "decorative_parameter_not_in_path",
          `interface \`${name}\`: \`${pname}\` is declared decorative but does not appear in \`${path || "(no path)"}\``,
        );
      }
    }
  }

  // An operation that produces no effect has nothing to reverse. Saying `reversible` there
  // answers a different question than the one asked, and both read-only cards in this project
  // said it — because the field is required and, until round 7, had no honest value for them.
  // A warning, not an error: the reading is a judgement about the card's own claims, and a
  // checker that hard-fails on judgement gets switched off.
  // `mutates` is the format's own word for "writes without a state change" (round 21: a card
  // for logging a set — transition null, mutates seven fields — was called read-only here).
  const mutates = fm["mutates"];
  const writesWithoutTransition = Array.isArray(mutates) && mutates.length > 0;
  if (fm["data_transition"] === null && !writesWithoutTransition && fm["provenance"] === "none" && fm["reversibility"] === "reversible") {
    warn("reversibility_overstated", "read-only operation claims `reversible`; nothing was done, so nothing can be undone");
  }

  // ── effect of a write ──────────────────────────────────────────────────────────────────────
  // Three truthful forms for a null transition: `mutates` (a write that names its fields),
  // `provenance: none` (nothing recorded AND nothing changed), or `records_only: true` — the
  // audit-only read: changes no domain state, records who asked. The third arrived from issue
  // #1: a compliance read had to pick between two lies, and the smaller lie was still a lie.
  if ("data_transition" in fm && fm["data_transition"] === null) {
    const provenance = fm["provenance"];
    const recordsOnly = isMap(provenance) && provenance.records_only === true;
    if (!writesWithoutTransition && provenance !== "none" && !recordsOnly) {
      err(
        "write_without_effect",
        "`data_transition: null` with neither `mutates`, `provenance: none`, nor `records_only: true` — the write does not say what it changes",
      );
    }
  }

  // ── cross-card references ──────────────────────────────────────────────────────────────────
  if (knownIds !== null) {
    const target = text(map(fm["reversibility"]).reversible_via);
    if (target && !knownIds.has(target)) {
      warn("undescribed_counterpart", `\`reversible_via\` points at undescribed \`${target}\``);
    }
    const serves = text(map(fm["serves_step"]).operation);
    if (serves !== undefined && !knownIds.has(serves)) {
      warn("undescribed_counterpart", `\`serves_step\` points at undescribed \`${serves}\``);
    }
  }

  return out;
}
