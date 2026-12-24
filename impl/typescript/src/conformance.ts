/**
 * The conformance corpora, run by this implementation.
 *
 * An implementation passes when, for each case, it reaches the same verdict AND reports the same
 * diagnostic codes. Agreeing that something is wrong while disagreeing on what is wrong is how
 * dialects start — so a missing code fails the case just as a wrong verdict does.
 */
import { readFileSync } from "node:fs";
import { basename, join } from "node:path";
import { readYaml } from "./readYaml.js";
import { CHECKS } from "./checks.js";
import { codesOf, errors, Finding, frontMatter, loadConfig, warnings } from "./core.js";
import { REPO, validate, validateForm, validateFormSchema, validateSchema, validateSource } from "./validate.js";

export interface CorpusResult {
  passed: number;
  failed: number;
}

const CARDS = join(REPO, "tests", "conformance");
const CHECKS_CORPUS = join(CARDS, "checks");

function report(name: string, problems: string[], reported: string[]): void {
  if (problems.length > 0) {
    console.log(`  FAIL  ${name}`);
    for (const problem of problems) console.log(`          ${problem}`);
    if (reported.length > 0) console.log(`          reported: ${reported.join(", ")}`);
  } else {
    console.log(`  ok    ${name}${reported.length > 0 ? `  [${reported.join(", ")}]` : ""}`);
  }
}

/** The card cases (`tests/conformance/cards/manifest.yaml`): does this card mean anything, and if not, why not. */
export function runCardCorpus(withSchema = true): CorpusResult {
  const manifest = readYaml(readFileSync(join(CARDS, "manifest.yaml"), "utf8"));
  let passed = 0;
  let failed = 0;

  for (const testCase of manifest.cases) {
    const path = join(CARDS, "cases", ...String(testCase.file).split("/"));
    const fm = frontMatter(path);
    const findings: Finding[] = !fm
      ? [new Finding("missing_required_field", "no front matter")]
      : fm["usedesign_form"] === 1
        ? [...(withSchema ? validateFormSchema(fm) : []), ...validateForm(fm, basename(path)), ...validateSource(path)]
        : [...(withSchema ? validateSchema(fm) : []), ...validate(fm, basename(path)), ...validateSource(path)];

    const failing = errors(findings);
    const verdict = failing.length > 0 ? "invalid" : "valid";
    const reported = codesOf(failing);
    const warned = codesOf(warnings(findings));

    const problems: string[] = [];
    if (verdict !== testCase.expect) problems.push(`expected ${testCase.expect}, got ${verdict}`);
    for (const code of testCase.codes ?? []) {
      if (!reported.includes(code)) problems.push(`missing code \`${code}\``);
    }
    // Warnings are part of the contract too: a rule that only warns is still a rule two
    // implementations must agree about, and until now nothing here compared them.
    for (const code of testCase.warnings ?? []) {
      if (!warned.includes(code)) problems.push(`missing warning \`${code}\``);
    }
    // And their absence (round 28): a rule that must stay quiet on a case is a rule too, and
    // `warnings:` alone could never tell a guard from a case that forgot to list a warning.
    for (const code of testCase.absent_warnings ?? []) {
      if (warned.includes(code)) problems.push(`unexpected warning \`${code}\``);
    }
    // And what a warning names: a code alone cannot tell the right group of outcomes from a
    // wrong one, so a case may also give text that one reported warning must contain.
    const details = warnings(findings).map((finding) => finding.detail);
    for (const text of testCase.warning_messages ?? []) {
      if (!details.some((detail) => detail.includes(text))) {
        problems.push(`no warning says "${text}"`);
      }
    }

    report(testCase.file, problems, reported);
    problems.length > 0 ? (failed += 1) : (passed += 1);
  }

  console.log(`\ncards conformance: ${passed} passed, ${failed} failed`);
  return { passed, failed };
}

/** The repository cases (`tests/conformance/checks/manifest.yaml`): do the cards still match what the repository does. */
export function runChecksCorpus(): CorpusResult {
  const manifest = readYaml(readFileSync(join(CHECKS_CORPUS, "manifest.yaml"), "utf8"));
  let passed = 0;
  let failed = 0;

  for (const testCase of manifest.cases) {
    const { config, base } = loadConfig(join(CHECKS_CORPUS, "cases", testCase.dir, "usedesign.config.yaml"));
    const runner = CHECKS[testCase.check ?? 1]!;
    const { findings, summary } = runner(config, base);

    const failing = errors(findings);
    const verdict = failing.length > 0 ? "fail" : "pass";
    const codes = codesOf(failing);
    const warned = codesOf(warnings(findings));

    const problems: string[] = [];
    if (verdict !== testCase.expect) problems.push(`expected ${testCase.expect}, got ${verdict}`);
    for (const code of testCase.codes ?? []) {
      if (!codes.includes(code)) problems.push(`missing code \`${code}\``);
    }
    for (const code of testCase.warnings ?? []) {
      if (!warned.includes(code)) problems.push(`missing warning \`${code}\``);
    }
    // Round 29, as the card corpus did in round 28: a check that must stay quiet is pinned too.
    for (const code of testCase.absent_warnings ?? []) {
      if (warned.includes(code)) problems.push(`unexpected warning \`${code}\``);
    }
    // Round 37, as in the card corpus: what a warning names, where the code alone would be right.
    const details = warnings(findings).map((finding) => finding.detail);
    for (const text of testCase.warning_messages ?? []) {
      if (!details.some((detail) => detail.includes(text))) problems.push(`no warning says "${text}"`);
    }
    // Round 33: a count the run prints is pinned too — "compared for N of M" is the line that makes
    // an unpressed control visible, and a code alone cannot hold it.
    for (const [key, value] of Object.entries((testCase.summary ?? {}) as Record<string, unknown>)) {
      if (summary[key] !== value) problems.push(`summary \`${key}\`: expected ${String(value)}, got ${String(summary[key] ?? null)}`);
    }

    report(testCase.dir, problems, [...codes, ...warned]);
    problems.length > 0 ? (failed += 1) : (passed += 1);
  }

  console.log(`\nchecks conformance: ${passed} passed, ${failed} failed`);
  return { passed, failed };
}
