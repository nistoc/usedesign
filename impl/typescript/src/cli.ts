#!/usr/bin/env node
/**
 * usedesign — the command line.
 *
 *   usedesign validate <path…>     cards and contracts against the schema and the cross-card rules
 *   usedesign check <config>       checks 1–6 against the repository
 *   usedesign scaffold | preview | gen openapi — see USAGE below
 *   usedesign conformance          the corpora this implementation must pass
 */
import { existsSync, readFileSync, statSync } from "node:fs";
import { readYaml } from "./readYaml.js";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { CHECKS, checkCoverage, checkForm, checkMaturity, checkRoutes, checkScreens, checkStorage } from "./checks.js";
import { causeOf, codesOf, collectKeyed, errors, Finding, frontMatter, loadConfig, once, warnings, whyUnreadable } from "./core.js";
import { runCardCorpus, runChecksCorpus } from "./conformance.js";
import { planScaffold, unaccountedRoutes, writeScaffold } from "./scaffold.js";
import { commandGen } from "./gen.js";
import { commandPreview } from "./preview.js";
import { type Declared, validate, validateForm, validateFormSchema, validateSchema, validateSource } from "./validate.js";

/**
 * The version is read from package.json, never written here. It was written here once, and the
 * published 0.3.0 introduced itself as 0.2.0 — the tool that checks other people's claims against
 * their code was making a claim about itself that nothing compared to anything. Found by asking
 * the published box its version while watching it run a rule only the new version has.
 */
function version(): string {
  const path = join(dirname(fileURLToPath(import.meta.url)), "..", "package.json");
  return JSON.parse(readFileSync(path, "utf8")).version;
}

const USAGE = `usedesign — one description per operation, checked against the repository

Usage:
  usedesign validate <path…>          validate cards and form contracts (files or directories)
  usedesign check <config>            run checks 1–6 against a usedesign.config.yaml
  usedesign scaffold <openapi.json> --out <dir>
                                      draft a card shell per undescribed route
  usedesign preview <config> --out <file.html>
                                      render form contracts as a three-rail wireframe page
  usedesign gen openapi <config> --out <file.json>
                                      derive an OpenAPI contract from the cards (contract-first)
  usedesign conformance [--cards|--checks]
                                      run the conformance corpora
  usedesign --help | --version

Options:
  --no-schema                        validate: skip the JSON Schema, keep the cross-card rules
  --config <file>                    scaffold: skip routes already declared or excluded
  --dry-run                          scaffold: print the arithmetic, write nothing
  --force                            scaffold: overwrite drafts already on disk
`;

function print(findings: Finding[], prefix = ""): void {
  for (const finding of findings) {
    console.log(`  ${finding.severity === "error" ? "ERROR  " : "warning"}  ${prefix}${finding}`);
  }
}

function summarise(title: string, findings: Finding[]): number {
  print(findings);
  console.log(`  → ${title}: ${errors(findings).length} error(s), ${warnings(findings).length} warning(s)\n`);
  return errors(findings).length;
}

/**
 * A named file that is a usedesign config, not a card: the natural wrong argument (issue #14).
 * Written as a plain YAML document or fenced like front matter — both are configs.
 */
function isUsedesignConfig(path: string, fm: Record<string, any> | null): boolean {
  if (fm && "usedesign_config" in fm) return true;
  try {
    const parsed = readYaml(readFileSync(path, "utf8"));
    return Boolean(parsed && typeof parsed === "object" && "usedesign_config" in parsed);
  } catch {
    return false;
  }
}

/**
 * The front matter of a file `validate` was given, or why there is none. A card or contract whose
 * front matter cannot be read carries none of the required keys (§8), so it is reported with its
 * cause, never skipped (round 29, issue #14): the same reading in both implementations.
 */
function readFront(path: string): { fm: Record<string, any> | null; problem: string } {
  // 1.4.2: a file that cannot be opened is named as such, with its cause — not read as bad YAML.
  const why = whyUnreadable(path);
  if (why) return { fm: null, problem: `cannot be read — ${why}` };
  let fm: unknown;
  try {
    fm = frontMatter(path);
  } catch (e) {
    // A system error carries `syscall`; a YAML error carries a `code` of its own (BAD_INDENT …).
    const sys = e as NodeJS.ErrnoException;
    if (sys.syscall) return { fm: null, problem: `cannot be read — ${causeOf(sys)}` };
    return { fm: null, problem: `front matter is not valid YAML — ${String((e as Error).message).split("\n")[0]}` };
  }
  if (Array.isArray(fm)) return { fm: null, problem: "front matter is a list — a card's fields are a mapping" };
  if (!fm) {
    return { fm: null, problem: "no front matter — the file must open with a `---` line, carry its fields, and close them with a second `---` line" };
  }
  return { fm: fm as Record<string, any>, problem: "" };
}

function commandValidate(paths: string[], withSchema: boolean): number {
  // Round 29 (issue #14): a path that exists and yields nothing to validate is refused, as a path
  // that does not exist is (exit 2). Before, it was dropped without a word and the summary
  // reported a clean result over an empty set — the config, the natural wrong argument, included.
  const refusals: string[] = [];
  // Each directory is collected once (1.4.3): the refusal and the run below collected it twice.
  const collected = new Map<string, Map<string, string>>();
  for (const path of paths) {
    // 1.4.1: refused here and named, as in the Python twin. 1.4.0 passed it on to `readFront`, which
    // read the ENOENT as front matter that is not valid YAML — counted a card, exit 1 instead of 2.
    if (!existsSync(path)) {
      refusals.push(`\`${path}\`: no such file or directory`);
      continue;
    }
    if (statSync(path).isDirectory()) {
      collected.set(path, collectKeyed([path]));
      if (collected.get(path)!.size === 0) {
        refusals.push(`\`${path}\` holds no card (*.op.md) and no form contract (*.contract.md) — nothing to validate`);
      }
    } else if (!/\.(op|contract)\.md$/.test(path)) {
      const { fm, problem } = readFront(path);
      if (problem.startsWith("cannot be read")) {
        refusals.push(`\`${path}\` ${problem}`);
      } else if (isUsedesignConfig(path, fm)) {
        refusals.push(`\`${path}\` is a usedesign config — \`usedesign check ${path}\` reads it; \`validate\` takes cards, form contracts or their directories`);
      } else if (!fm) {
        refusals.push(`\`${path}\` has no front matter — it is neither a card nor a form contract`);
      }
    }
  }
  if (refusals.length > 0) {
    for (const refusal of refusals) console.error(`usedesign validate: ${refusal}`);
    return 2;
  }
  const keyed = new Map<string, string>();
  for (const path of paths) {
    for (const [found, real] of collected.get(path) ?? collectKeyed([path])) if (!keyed.has(found)) keyed.set(found, real);
  }
  const files = once(keyed);
  // Two document kinds share one command, told apart by the front-matter marker. Cross-reference
  // sets are per-kind: a form's `opens` must name a form, never an operation.
  type Doc = { path: string; fm: Record<string, any> };
  const cards: Doc[] = [];
  const forms: Doc[] = [];
  // A card or contract file without front matter — one empty line or a heading above the opening
  // fence — used to vanish from the count. It is counted and named now, with its cause.
  const unreadable: { path: string; problem: string }[] = [];
  for (const path of files) {
    const { fm, problem } = readFront(path);
    if (fm) (fm["usedesign_form"] === 1 ? forms : cards).push({ path, fm });
    else unreadable.push({ path, problem });
  }
  // One id, one document (1.4.3). Kept by id, the second file of an id replaced the first, and one
  // card left the run without a word — `2 card(s)` for three files; so did two cards without an
  // id. Which of the two the others point at cannot be told, so the run stops and names both.
  const twins: string[] = [];
  for (const documents of [cards, forms]) {
    const first = new Map<string, string>();
    for (const { path, fm } of documents) {
      const id = fm["id"];
      if (typeof id !== "string" || !id) continue;
      const before = first.get(id);
      if (before === undefined) first.set(id, path);
      else twins.push(`\`${before}\` and \`${path}\` carry the same id \`${id}\` — an id names one document, and the others point at it by that id`);
    }
  }
  if (twins.length > 0) {
    for (const twin of twins) console.error(`usedesign validate: ${twin}`);
    return 2;
  }
  const unreadableForms = unreadable.filter(({ path }) => path.endsWith(".contract.md")).length;
  const idsOf = (documents: Doc[]) =>
    new Set(documents.map(({ fm }) => fm["id"]).filter((id): id is string => typeof id === "string"));
  const known = idsOf(cards);
  const knownForms = idsOf(forms);
  const cardsById = new Map<string, Record<string, any>>();
  for (const { fm } of cards) if (typeof fm["id"] === "string") cardsById.set(fm["id"], fm);
  // By id as String() writes it, then by path.
  const before = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0);
  const inOrder = (documents: Doc[]) =>
    [...documents].sort((a, b) => before(String(a.fm["id"]), String(b.fm["id"])) || before(a.path, b.path));

  let errorCount = 0;
  let warningCount = 0;
  const show = (path: string, findings: Finding[]) => {
    print(findings, `${path.split(/[\\/]/).pop()}: `);
    errorCount += errors(findings).length;
    warningCount += warnings(findings).length;
  };
  for (const { path, problem } of unreadable) show(path, [new Finding("missing_required_field", problem)]);
  // What the cards silenced on purpose (round 35): outcomes declared unreachable and groups declared
  // shown alike are compared with nothing, so they are counted here — a number, not prose. The line
  // is printed only when there is something to count, so a run without them prints what 1.10 did.
  // Round 36 adds the outcomes a screen stays silent about on purpose, as a third number printed only
  // when it is not zero, so a run without `silent` prints what 1.11 did.
  const declared: Declared = { unreachable: 0, shownAlike: 0, silent: 0 };
  for (const { path, fm } of inOrder(cards)) {
    show(path, [...(withSchema ? validateSchema(fm) : []), ...validate(fm, path, known, declared), ...validateSource(path)]);
  }
  for (const { path, fm } of inOrder(forms)) {
    show(path, [...(withSchema ? validateFormSchema(fm) : []), ...validateForm(fm, path, knownForms, cards.length > 0 ? known : null, cards.length > 0 ? cardsById : null), ...validateSource(path)]);
  }
  if (declared.unreachable > 0 || declared.shownAlike > 0 || declared.silent > 0) {
    console.log(
      `\ndeclared: ${declared.unreachable} outcome(s) unreachable from their screen, ` +
        `${declared.shownAlike} group(s) shown alike on purpose` +
        (declared.silent > 0 ? `, ${declared.silent} outcome(s) kept silent on purpose` : ""),
    );
  }
  console.log(
    `\n${cards.length + unreadable.length - unreadableForms} card(s), ${forms.length + unreadableForms} form contract(s): ` +
      `${errorCount} error(s), ${warningCount} warning(s)`,
  );
  return errorCount > 0 ? 1 : 0;
}

function commandCheck(configPath: string): number {
  const { config, base } = loadConfig(configPath);

  // `checks: [5]` scopes which checks apply to THIS repository. A frontend serves no routes and
  // owns no tables; running checks 1–4 there fails on inputs that cannot exist, and a check that
  // always fails gets ignored. The scope is declared in the config — visible in review — and
  // within it "cannot run" still means "not passed".
  const scope = (config as any).checks as number[] | undefined;
  const inScope = (n: number) => !scope || scope.includes(n);
  let errorCount = 0;

  if (inScope(1)) {
  const routes = checkRoutes(config, base);
  const s = routes.summary as Record<string, any>;
  console.log(`inventory:  ${s["served"]} route(s) served${s["served_commands"] ? ` and ${s["served_commands"]} command(s)` : ""}${s["produced_by"] ? `, produced by ${s["produced_by"]}` : ""}`);
  console.log(`cards:      ${s["declared"]} REST route(s)${s["declared_commands"] ? ` and ${s["declared_commands"]} command(s)` : ""} declared` + (s["designed_ahead"] ? `, ${s["designed_ahead"]} designed ahead of the code` : ""));
  console.log(`excluded:   ${s["excluded"]} route(s)`);
  for (const [pattern, count] of Object.entries(s["hidden_per_rule"] as Record<string, number>)) {
    console.log(`              ${pattern} → ${count}`);
  }
  console.log();
  errorCount += summarise("check 1 (no wild endpoints)", routes.findings);
  }

  if (inScope(2)) {
  const coverage = checkCoverage(config, base);
  const c = coverage.summary as Record<string, any>;
  console.log(`report:     ${c["report_cases"]} test case(s)`);
  const byInheritance = c["inherited"] ? ` (${c["inherited"]} by inheritance)` : "";
  const kinds = [
    c["gaps_harness"] ? `${c["gaps_harness"]} need a harness change` : "",
    c["gaps_unreachable"] ? `${c["gaps_unreachable"]} unreachable` : "",
  ].filter(Boolean);
  console.log(`steps:      ${c["proven"]} proven${byInheritance}, ${c["unproven"]} not`);
  console.log(`gaps:       ${c["gaps"]} declared${kinds.length ? ` (${kinds.join(", ")})` : ""}\n`);
  errorCount += summarise("check 2 (no unproven steps)", coverage.findings);
  }

  if (inScope(3)) {
  const maturity = checkMaturity(config, base);
  const m = maturity.summary as Record<string, any>;
  console.log(
    `cards:      ${m["cards"]} card(s), ${m["paths_checked"]} evidence path(s) checked` +
      (m["code_root"] ? "" : " — no `code_root`, path check NOT RUN"),
  );
  console.log(`horizon:    ${m["horizon"]} days\n`);
  errorCount += summarise("check 3 (no inflated maturity)", maturity.findings);
  }

  if (inScope(4)) {
  const storage = checkStorage(config, base);
  const g = storage.summary as Record<string, any>;
  console.log(
    `storage:    ${g["stores"]} store(s)${g["produced_by"] ? `, produced by ${g["produced_by"]}` : ""}` +
      `; ${g["claims"]} claim(s) in cards touching ${g["touched"]}`,
  );
  errorCount += summarise("check 4 (no imagined storage)", storage.findings);
  }

  // Check 5 is opt-in: a backend repository has no forms, and a missing section must not read
  // as a failure there. Naming it in `checks:` or declaring `forms:` opts in; then absence of
  // the inventory IS a failure.
  if (scope ? scope.includes(5) : (config as any).forms) {
    const form = checkForm(config, base);
    const f = form.summary as Record<string, any>;
    console.log(
      `forms:      ${f["contracts"]} contract(s) against ${f["screens"]} rendered screen(s)` +
        (f["designed_ahead"] ? `, ${f["designed_ahead"]} designed ahead of the code` : "") +
        (f["produced_by"] ? `, produced by ${f["produced_by"]}` : ""),
    );
    // Round 33: the controls whose recorded calls were compared, out of those whose contract says
    // what they call — so that a control the inventory never pressed is a visible silence.
    // Round 34: and apart, those whose `calls` names an operation — `calls: null` is in M too.
    if (f["calls_stated"] !== undefined) {
      console.log(
        `calls:      compared for ${f["calls_compared"]} of ${f["calls_stated"]} control(s) whose contract states \`calls\`` +
          ` (${f["calls_named_compared"]} of ${f["calls_named_stated"]} that name an operation)` +
          (f["calls_comparable"] ? "" : " — no cards to tell a read from a write, NOT COMPARED"),
      );
    }
    // Round 37: what was never rendered, apart from what was rendered otherwise. A first run whose
    // inventory covers half the states mixed the two in one count. Printed only when there is some.
    if (f["unrendered"]) {
      console.log(
        `unrendered: ${f["unrendered"]} finding(s) name a state or a screen the inventory never rendered, where nothing was compared; ` +
          `${f["differing"]} differ from what it rendered`,
      );
    }
    errorCount += summarise("check 5 (the form matches its contract)", form.findings);
  }

  // Check 6 is opt-in as check 5 is (round 37): naming it in `checks:` or writing `no_screen:`.
  if (scope ? scope.includes(6) : (config as any).no_screen) {
    const screens = checkScreens(config, base);
    const p = screens.summary as Record<string, any>;
    console.log(
      `screens:    ${p["described"]} of ${p["cards"]} card(s) describe a screen, ` +
        `${p["explained"]} have none for a stated reason, ${p["unexplained"]} have none and no reason`,
    );
    errorCount += summarise("check 6 (a screen or a reason)", screens.findings);
  }

  return errorCount > 0 ? 1 : 0;
}

/**
 * Generate draft cards for routes nobody has described yet.
 *
 * The arithmetic is printed because it is the point: generated + skipped-as-declared +
 * skipped-as-excluded must equal the routes served. A command that quietly dropped the remainder
 * would read exactly like one that covered everything.
 */
function commandScaffold(openapiPath: string, outDir: string, configPath: string | undefined, dryRun: boolean, force: boolean): number {
  let config = null;
  let base: string | null = null;
  if (configPath) ({ config, base } = loadConfig(configPath));

  const plan = planScaffold(openapiPath, outDir, config, base);
  print(plan.findings);

  console.log(`routes:     ${plan.total} served, read from ${openapiPath}`);
  console.log(`drafts:     ${plan.drafts.length} to write into ${outDir}`);
  console.log(`skipped:    ${plan.skippedDeclared.length} already declared by a card`);
  for (const skip of plan.skippedDeclared) console.log(`              ${skip.route} → ${skip.by.join(", ")}`);
  console.log(`            ${plan.skippedExcluded.length} excluded by the config`);
  for (const skip of plan.skippedExcluded) console.log(`              ${skip.route} → ${skip.reason}`);

  const unaccounted = unaccountedRoutes(plan);
  if (unaccounted) {
    console.log("");
    print([unaccounted]);
    return 1;
  }
  console.log(`            → ${plan.drafts.length} + ${plan.skippedDeclared.length} + ${plan.skippedExcluded.length} = ${plan.total} ✓`);

  // An ERROR line is exit 1 here as in `validate` and `check`. Up to 1.7.1 `openapi_empty` — a
  // document with no routes, almost always a failed dump — was printed as ERROR and exited 0, and
  // a pipeline that read the exit code went on as if the routes had been drafted.
  if (errors(plan.findings).length > 0) {
    console.log("\nnothing written: an ERROR above — fix what it names, then run again.");
    return 1;
  }

  if (plan.existing.length > 0) {
    console.log(`\nexisting:   ${plan.existing.length} draft(s) already on disk — ${force ? "OVERWRITTEN (--force)" : "left untouched"}`);
  }

  if (dryRun) {
    console.log("\ndry run: nothing written.");
    return 0;
  }

  const { written, kept } = writeScaffold(plan, outDir, force);
  console.log(`\nwritten:    ${written}${kept ? `, kept ${kept} existing` : ""}`);
  console.log("Every draft fails `usedesign validate` by design. Fill it in, then MOVE it into cards/.");
  return 0;
}

/**
 * The value written after `flag`, or undefined when the flag is absent. Up to 1.7.1 `gen` and
 * `preview` read `rest[rest.indexOf("--out") + 1]`, and an absent flag's index is -1: `rest[0]`
 * became the output. `preview <config>` wrote its page over the config, `gen openapi <config>` a
 * file named `openapi`, and both exited 0.
 */
function valueAfter(args: string[], flag: string): string | undefined {
  const at = args.indexOf(flag);
  return at === -1 ? undefined : args[at + 1];
}

function main(argv: string[]): number {
  const args = argv.slice(2);
  if (args.length === 0 || args.includes("--help") || args.includes("-h")) {
    console.log(USAGE);
    return args.length === 0 ? 2 : 0;
  }
  if (args.includes("--version") || args.includes("-v")) {
    console.log(`usedesign ${version()} (SPEC v1.15)`);
    return 0;
  }

  const [command, ...rest] = args;
  const flags = rest.filter((a) => a.startsWith("--"));
  const positional = rest.filter((a) => !a.startsWith("--"));

  switch (command) {
    case "validate":
      if (positional.length === 0) {
        console.error("usedesign validate: name at least one card or directory");
        return 2;
      }
      return commandValidate(positional, !flags.includes("--no-schema"));

    case "check":
      if (positional.length !== 1) {
        console.error("usedesign check: name exactly one usedesign.config.yaml");
        return 2;
      }
      return commandCheck(positional[0]!);

    case "scaffold": {
      // `--out dir` and `--config file` take a value, so the value must not be mistaken for a
      // positional argument. Parsed explicitly rather than by filtering on a leading dash.
      const takesValue = new Set(["--out", "--config"]);
      const values = new Map<string, string>();
      const free: string[] = [];
      for (let i = 0; i < rest.length; i += 1) {
        const argument = rest[i]!;
        if (takesValue.has(argument)) {
          const value = rest[i + 1];
          if (!value || value.startsWith("--")) {
            console.error(`usedesign scaffold: ${argument} needs a value`);
            return 2;
          }
          values.set(argument, value);
          i += 1;
        } else if (!argument.startsWith("--")) {
          free.push(argument);
        }
      }
      if (free.length !== 1) {
        console.error(
          "usedesign scaffold: name exactly one OpenAPI document\n" +
            "  usedesign scaffold <openapi.json> --out <dir> [--config <usedesign.config.yaml>] [--dry-run] [--force]",
        );
        return 2;
      }
      const outDir = values.get("--out");
      if (!outDir) {
        console.error("usedesign scaffold: --out <dir> is required — drafts must not land among real cards");
        return 2;
      }
      return commandScaffold(free[0]!, outDir, values.get("--config"), flags.includes("--dry-run"), flags.includes("--force"));
    }

    case "gen": {
      const out = valueAfter(rest, "--out");
      const free = rest.filter((a, i) => !a.startsWith("--") && rest[i - 1] !== "--out");
      if (free.length !== 2 || free[0] !== "openapi" || !out || out.startsWith("--")) {
        console.error("usedesign gen: usage — usedesign gen openapi <usedesign.config.yaml> --out <file.json>");
        return 2;
      }
      return commandGen(free[1]!, out, loadConfig);
    }

    case "preview": {
      const out = valueAfter(rest, "--out");
      const free = rest.filter((a, i) => !a.startsWith("--") && rest[i - 1] !== "--out");
      if (free.length !== 1 || !out || out.startsWith("--")) {
        console.error("usedesign preview: usage — usedesign preview <usedesign.config.yaml> --out <file.html>");
        return 2;
      }
      return commandPreview(free[0]!, out, loadConfig);
    }

    case "conformance": {
      const cardsOnly = flags.includes("--cards");
      const checksOnly = flags.includes("--checks");
      let failed = 0;
      if (!checksOnly) failed += runCardCorpus(!flags.includes("--no-schema")).failed;
      if (!cardsOnly) failed += runChecksCorpus().failed;
      return failed > 0 ? 1 : 0;
    }

    default:
      console.error(`usedesign: unknown command \`${command}\`\n`);
      console.log(USAGE);
      return 2;
  }
}

try {
  process.exit(main(process.argv));
} catch (exc) {
  console.error(`usedesign: ${(exc as Error).message}`);
  process.exit(2);
}

export { CHECKS, codesOf };
