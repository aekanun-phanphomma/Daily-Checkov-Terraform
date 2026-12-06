"""The correctness gates. Nothing is published unless every one passes.

The LLM only drafts; these functions decide. Each gate raises GateFailure
with the verbatim tool output, which generate.py feeds back to the model as
a repair prompt. A failure the model cannot fix (the check has no guideline
URL, say) is raised with repairable=False so the generator moves straight on
to the next rule instead of burning a repair on it.

  G1  schema        content JSON matches schemas/content.schema.json
  G2  safety        HCL parses; no module/provisioner/external data/etc.
  G3  terraform     fmt + init -backend=false + validate, in a temp copy
  G4  bad fails     checkov on bad/ reports <ID> in failed_checks
  G5  good passes   checkov on good/: <ID> passed, and no P1 check for the
                    same resource type failed; guideline URL present
  G6  post text     English, plain, no URLs/hashtags/emoji, length bounds
  G6b fresh         no stock opener or formula line; does not open or
                    close the way the last few posts did
  G7  diagram       schema, distinct role labels, code_diff copied from the code
  G7b cartoon       the layout's fields present, accent inside the headline, no
                    number that is not in the code, no stock opener, value
                    table evidenced by Checkov or the check source, headline
                    does not start like a recent one
  G8  render        the spec fits the 1200x1500 card (in render.py)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import jsonschema

from common import SCHEMAS_DIR, Rule, checkov_bin, log

# Pinned per cloud and written by us, never by the model (see the system
# prompt). Two reasons: `terraform validate` on azurerm fails without the
# `features {}` block, and an LLM-written `terraform {}` block is one more
# place for a hallucinated version constraint. The same file ships in the
# published bundle so a reader's `terraform validate` matches ours.
PROVIDERS: dict[str, dict[str, str]] = {
    "aws": {
        "name": "aws", "source": "hashicorp/aws", "version": "~> 6.0",
        "block": 'provider "aws" {\n  region = "us-east-1"\n}\n',
    },
    "azure": {
        "name": "azurerm", "source": "hashicorp/azurerm", "version": "~> 4.0",
        "block": 'provider "azurerm" {\n  features {}\n}\n',
    },
    "gcp": {
        "name": "google", "source": "hashicorp/google", "version": "~> 7.0",
        "block": ('provider "google" {\n  project = "example-project"\n'
                  '  region  = "us-central1"\n}\n'),
    },
}
RESOURCE_PREFIX = {"aws": "aws_", "azure": "azurerm_", "gcp": "google_"}

TOOL_TIMEOUT = 300           # seconds; init downloads a ~100-600 MB provider
MAX_TOOL_OUTPUT = 4000       # chars of tool output handed back to the model

THAI = re.compile(r"[฀-๿]")
EMOJI = re.compile(r"[☀-➿\U0001F000-\U0001FAFF]")
URL = re.compile(r"https?://|www\.", re.I)
HASHTAG = re.compile(r"(^|\s)#\w")


@dataclass
class GateFailure(Exception):
    gate: str
    detail: str
    repairable: bool = True

    def __str__(self) -> str:
        return f"{self.gate}: {self.detail[:300]}"


def providers_tf(cloud: str) -> str:
    p = PROVIDERS[cloud]
    return (
        "terraform {\n  required_providers {\n"
        f"    {p['name']} = {{\n      source  = \"{p['source']}\"\n"
        f"      version = \"{p['version']}\"\n    }}\n  }}\n}}\n\n{p['block']}"
    )


def _run(cmd: list[str], cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=TOOL_TIMEOUT, env=env, check=False,
    )


def _tail(text: str) -> str:
    text = text.strip()
    return text if len(text) <= MAX_TOOL_OUTPUT else "...\n" + text[-MAX_TOOL_OUTPUT:]


# --------------------------------------------------------------------------
# G1 schema
# --------------------------------------------------------------------------

def _schema(name: str) -> dict:
    return json.loads((SCHEMAS_DIR / name).read_text(encoding="utf-8"))


def check_schema(data: dict, schema_name: str, gate: str) -> None:
    validator = jsonschema.Draft202012Validator(_schema(schema_name))
    errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
    if errors:
        detail = "\n".join(
            f"- at {'/'.join(map(str, e.path)) or '(root)'}: {e.message[:200]}"
            for e in errors[:10])
        raise GateFailure(gate, detail)


def drop_extra_keys(data: dict, schema_name: str) -> None:
    """Remove top-level keys the schema does not define, in place.

    Smaller models like to add a "metadata" or "notes" key. That is noise,
    not an error worth a repair round trip; missing or malformed keys still
    fail the schema.
    """
    known = _schema(schema_name)["properties"].keys()
    for key in [k for k in data if k not in known]:
        log.info("dropping unexpected key %r from model output", key)
        del data[key]


def gate_schema(content: dict) -> None:
    drop_extra_keys(content, "content.schema.json")
    check_schema(content, "content.schema.json", "G1 schema")
    unknown = [k for k, v in content.items() if "UNKNOWN" in json.dumps(v)]
    if unknown:
        # The model followed the rules and told us it lacks a fact. Retrying
        # the same rule with the same context will not produce that fact.
        raise GateFailure("G1 schema", f"model answered UNKNOWN in {unknown}",
                          repairable=False)


# --------------------------------------------------------------------------
# G2 safety: the model's HCL is about to be fed to `terraform init`
# --------------------------------------------------------------------------

def gate_safety(tf: str, label: str, rule: Rule) -> None:
    """Static allowlist check before any tool touches the code.

    `terraform init` downloads whatever the configuration asks for. A module
    with a git source, a third-party provider, a provisioner or an external
    data source in model output would mean running untrusted code on the
    runner, so they are rejected here -- before init, not after.
    """
    import hcl2

    gate = "G2 safety"
    try:
        parsed = hcl2.loads(tf)
    except Exception as exc:                  # lark raises several types
        raise GateFailure(gate, f"{label}: HCL does not parse: {exc}")

    forbidden = {"module", "terraform", "provider"} & parsed.keys()
    if forbidden:
        raise GateFailure(gate, f"{label}: remove the {sorted(forbidden)} "
                          "block(s); the pipeline supplies providers.tf")

    prefix = RESOURCE_PREFIX[rule.cloud]
    types: set[str] = set()
    for kind in ("resource", "data"):
        for block in parsed.get(kind, []):
            for rtype, instances in block.items():
                types.add(rtype)
                if not rtype.startswith(prefix):
                    raise GateFailure(gate, f"{label}: {kind} type {rtype!r} is not "
                                      f"allowed; use only {prefix}* types")
                if "provisioner" in json.dumps(instances):
                    raise GateFailure(gate, f"{label}: provisioners are not allowed")
    if rule.resource not in types:
        raise GateFailure(gate, f"{label}: must declare a {rule.resource!r} block "
                          f"(found: {sorted(types) or 'none'})")


# --------------------------------------------------------------------------
# G3 terraform fmt / init / validate
# --------------------------------------------------------------------------

def gate_terraform(bundle: Path) -> None:
    """Validate bad/ and good/ in a scratch copy, then format the originals.

    init runs in a temp copy so `.terraform/` (hundreds of MB of provider
    binaries) and the lock file never land in out/ -- they would otherwise be
    uploaded as an artifact and committed to the public repo every day.
    TF_PLUGIN_CACHE_DIR makes the second init (and every repair) reuse the
    provider downloaded by the first.
    """
    env = dict(os.environ)
    cache = Path(tempfile.gettempdir()) / "checkov-daily-plugin-cache"
    cache.mkdir(exist_ok=True)
    env["TF_PLUGIN_CACHE_DIR"] = str(cache)
    env["TF_IN_AUTOMATION"] = "1"

    for side in ("bad", "good"):
        src = bundle / side
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / side
            shutil.copytree(src, work)
            for cmd in (["terraform", "init", "-backend=false", "-input=false", "-no-color"],
                        ["terraform", "validate", "-no-color"]):
                proc = _run(cmd, work, env)
                if proc.returncode != 0:
                    raise GateFailure("G3 terraform",
                                      f"{side}/: `{' '.join(cmd[:2])}` failed:\n"
                                      + _tail(proc.stdout + proc.stderr))
        # Formatting is fixed, not failed: a misaligned `=` is not worth a
        # repair round trip. The published code is always fmt-clean.
        proc = _run(["terraform", "fmt", "-no-color", "."], src)
        if proc.returncode != 0:
            raise GateFailure("G3 terraform", f"{side}/: terraform fmt failed:\n"
                              + _tail(proc.stdout + proc.stderr))


# --------------------------------------------------------------------------
# G4 / G5 checkov
# --------------------------------------------------------------------------

@dataclass
class CheckovResult:
    passed: set[str]
    failed: set[str]
    guidelines: dict[str, str]
    raw: str


def run_checkov(directory: Path, check_ids: list[str]) -> CheckovResult:
    """`checkov -d DIR --check IDS -o json`, parsed.

    The exit code is ignored on purpose: it is 1 whenever anything fails,
    which for bad/ is the expected outcome. The JSON is the only signal.
    It is a dict for a single framework, a list for several, and a bare
    summary (no "results") when nothing was scanned -- all three handled.
    """
    proc = _run([*checkov_bin(), "-d", ".", "--framework", "terraform",
                 "--check", ",".join(check_ids), "-o", "json", "--compact"],
                directory)
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise GateFailure("checkov", "checkov did not return JSON:\n"
                          + _tail(proc.stdout + proc.stderr), repairable=False)
    reports = report if isinstance(report, list) else [report]
    passed, failed, guidelines = set(), set(), {}
    for rep in reports:
        results = rep.get("results", {})
        for check in results.get("passed_checks", []):
            passed.add(check["check_id"])
            if check.get("guideline"):
                guidelines[check["check_id"]] = check["guideline"]
        for check in results.get("failed_checks", []):
            failed.add(check["check_id"])
            if check.get("guideline"):
                guidelines[check["check_id"]] = check["guideline"]
    summary = json.dumps([
        {"check_id": c["check_id"], "result": c["check_result"]["result"],
         "resource": c.get("resource"),
         "evaluated_keys": c["check_result"].get("evaluated_keys")}
        for rep in reports
        for key in ("passed_checks", "failed_checks")
        for c in rep.get("results", {}).get(key, [])
    ], indent=1)
    return CheckovResult(passed, failed, guidelines, summary)


def gate_bad_fails(bundle: Path, rule: Rule) -> CheckovResult:
    result = run_checkov(bundle / "bad", [rule.id])
    if rule.id not in result.failed:
        raise GateFailure("G4 bad must FAIL",
                          f"checkov did not report {rule.id} as failed for bad_tf. "
                          f"Results:\n{result.raw}")
    return result


def gate_good_passes(bundle: Path, rule: Rule, catalog: list[Rule]) -> CheckovResult:
    # "Clean" means: the fix does not trip any other P1 rule we teach for the
    # same resource type. Not "passes every Checkov check" -- most minimal
    # examples fail a dozen unrelated checks (tags, logging, KMS), and the
    # post says it focuses on one rule.
    siblings = sorted({r.id for r in catalog
                       if r.resource == rule.resource and r.priority == "P1"} | {rule.id})
    result = run_checkov(bundle / "good", siblings)
    if rule.id not in result.passed or result.failed:
        raise GateFailure("G5 good must PASS",
                          f"expected {rule.id} passed and none of {siblings} failed. "
                          f"Results:\n{result.raw}")
    return result


def require_guideline(*results: CheckovResult, rule: Rule) -> str:
    for result in results:
        url = result.guidelines.get(rule.id, "")
        if url.startswith("https://"):
            return url
    raise GateFailure("G5 good must PASS",
                      f"Checkov returned no guideline URL for {rule.id}; every "
                      "post must cite one", repairable=False)


# --------------------------------------------------------------------------
# G6 post text
# --------------------------------------------------------------------------

def _plain_english(text: str, where: str, gate: str) -> None:
    for pattern, what in ((THAI, "Thai characters"), (EMOJI, "emoji"),
                          (URL, "a URL"), (HASHTAG, "a hashtag")):
        if pattern.search(text):
            raise GateFailure(gate, f"{where} contains {what}; posts are plain "
                              "English and the pipeline adds links and hashtags")


def gate_post(content: dict, recent: list[str] = ()) -> None:
    gate = "G6 post text"
    _plain_english(content["post_en"], "post_en", gate)
    if "```" in content["post_en"] or "resource \"" in content["post_en"]:
        raise GateFailure(gate, "post_en contains code; code lives in the image")
    for i, line in enumerate(content["why_it_matters"]):
        _plain_english(line, f"why_it_matters[{i}]", gate)
    gate_fresh(content["post_en"], recent)


# What made the first posts read alike was structure, not wording: word-
# trigram overlap between them was at most 0.08, yet three of four opened
# "Leaving/Exposing ..." and every one had a "Checkov check CKV_X
# evaluates ..." paragraph and a "How do you ..." closer. So G6b checks
# those seams, not text similarity.
STOCK_OPENERS = re.compile(r"^(leaving|exposing|publicly|unrestricted|misconfigured|"
                           r"imagine|did you know|in today's)\b", re.I)
FORMULA_LINE = re.compile(r"^checkov (check|rule) CKV_\w+ (evaluates|inspects|flags|checks|"
                          r"ensures|verifies)", re.I | re.M)


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _words(line: str, n: int) -> tuple[str, ...]:
    return tuple(re.findall(r"[a-z0-9']+", line.lower())[:n])


def gate_fresh(post: str, recent: list[str]) -> None:
    """G6b: today's post must not open or close the way recent ones did."""
    gate = "G6b fresh"
    lines = _lines(post)
    if STOCK_OPENERS.match(lines[0]):
        raise GateFailure(gate, f"first line opens with a stock word: {lines[0][:60]!r}")
    if FORMULA_LINE.search(post):
        raise GateFailure(gate, "post contains the 'Checkov check CKV_X evaluates ...' "
                          "formula line; say what the check fails in plain words")
    for other in recent:
        other_lines = _lines(other)
        if not other_lines:
            continue
        if _words(lines[0], 1) == _words(other_lines[0], 1):
            raise GateFailure(gate, f"first word repeats a recent post's opening "
                              f"({other_lines[0][:60]!r}); open differently")
        if len(lines) > 1 and _words(lines[-1], 3) == _words(other_lines[-1], 3):
            raise GateFailure(gate, f"last line repeats a recent post's closing "
                              f"({other_lines[-1][:60]!r}); close differently")


# --------------------------------------------------------------------------
# G7 diagram spec
# --------------------------------------------------------------------------

def normalize_code_line(line: str) -> str:
    """Strip a trailing `# comment` and collapse runs of whitespace.

    `terraform fmt` aligns `=` across a block, so `block_public_acls = true`
    in a diff line never matches the formatted code character for character.
    """
    line = re.sub(r"\s+#.*$", "", line)
    return " ".join(line.split())


def gate_diagram(spec: dict, bad_tf: str, good_tf: str) -> None:
    gate = "G7 diagram"
    drop_extra_keys(spec, "diagram.schema.json")
    # Models copy diff lines with fmt's alignment ("-   x       = 1"). The
    # comparison below ignores whitespace anyway, so normalise first rather
    # than spend a repair on it -- and the card shows "- x = 1", not columns.
    spec["code_diff"] = [
        f"{line[0]} {normalize_code_line(line[1:])}"
        if isinstance(line, str) and line[:1] in "-+" and line[1:].strip() else line
        for line in spec.get("code_diff", [])
    ]
    check_schema(spec, "diagram.schema.json", gate)
    _plain_english(json.dumps(spec, ensure_ascii=False), "diagram_spec", gate)

    # The schema already forces the shape attacker -> gate -> target, so the
    # old failure ("NSG rule" drawn as both source and target) cannot be
    # expressed. What is left is four roles sharing a name, which reads the
    # same way: the picture would show one thing guarding itself.
    roles = {role: spec[role]["label"] for role in ("attacker", "gate", "target", "ally")
             if role in spec}
    seen: dict[str, str] = {}
    for role, label in roles.items():
        key = " ".join(label.lower().split())
        if key in seen:
            raise GateFailure(gate, f"{seen[key]} and {role} have the same label "
                              f"{label!r}; each role is a different thing")
        seen[key] = role

    code = {"-": {normalize_code_line(l) for l in bad_tf.splitlines()},
            "+": {normalize_code_line(l) for l in good_tf.splitlines()}}
    signs = set()
    for line in spec["code_diff"]:
        sign, body = line[0], normalize_code_line(line[2:])
        signs.add(sign)
        if body not in code[sign]:
            side = "bad_tf" if sign == "-" else "good_tf"
            raise GateFailure(gate, f"code_diff line {line!r} does not appear in {side}")
    if signs != {"-", "+"}:
        raise GateFailure(gate, "code_diff needs at least one '-' and one '+' line")


# --------------------------------------------------------------------------
# G7b cartoon card text
# --------------------------------------------------------------------------

# Fields each layout draws. The schema keeps them optional (one schema for
# all layouts) so this gate can say plainly which one is missing.
LAYOUT_FIELDS = {
    "spot": ("bubble_bad", "bubble_good"),
    "path": ("steps",),
    "myth": ("myth", "fact"),
    "inside": ("value_table",),
    "review": ("bubble_bad", "bubble_good"),
}
# Text drawn on the card, checked for invented numbers.
CARD_TEXT = ("headline", "sub", "bubble_bad", "bubble_good", "myth", "fact")
# Names that contain a digit without being a number anyone could invent.
TECH_NAMES = {"s3", "ec2", "ipv4", "ipv6", "http/2", "tls1.2", "tls1.3", "sha256",
              "sha-256", "aes256", "aes-256", "imdsv1", "imdsv2", "oauth2", "k8s"}
RECENT_HEADLINES = 10
_DIGIT_TOKEN = re.compile(r"\S*\d\S*")
_CODE_TOKEN = re.compile(r"[\w./:*-]*\d[\w./:*-]*")
_NUMBER = re.compile(r"(?<!\w)\d+(?:\.\d+)*")      # not the 3 of "s3"


def code_numbers(code: str) -> set[str]:
    """Every digit-bearing token of the code, whole ("10.0.0.0/16") and as
    its number runs ("10.0.0.0", "16"). Whole tokens, not substrings: a
    "3" on the card must not pass because the code says aws_s3_bucket."""
    tokens = {_strip_token(t).lower() for t in _CODE_TOKEN.findall(code)}
    return tokens | set(_NUMBER.findall(code))


def _strip_token(token: str) -> str:
    return token.strip(".,;:!?'\"()[]{}")


def _value_of(line: str) -> str:
    """'key = value' -> value without quotes; anything else -> ''."""
    if "=" not in line:
        return ""
    # ["0.0.0.0/0"] and "0.0.0.0/0" are the same value on the card.
    return line.split("=", 1)[1].strip().strip("[]").strip().strip('"').lower()


def gate_cartoon(spec: dict, bad_tf: str, good_tf: str, source_code: str = "",
                 recent_headlines: list[str] = ()) -> None:
    """G7b: the cartoon card's words are as checked as its code.

    Run after G7 (schema, code_diff copied from the code) on a spec whose
    layout the pipeline has set from today's post format.
    """
    gate = "G7b cartoon"
    layout = spec.get("layout")
    if layout not in LAYOUT_FIELDS:
        raise GateFailure(gate, f"unknown layout {layout!r}", repairable=False)
    missing = [f for f in LAYOUT_FIELDS[layout] if not spec.get(f)]
    if missing:
        raise GateFailure(gate, f"today's layout is {layout!r}, which draws {missing}; "
                          "add them")

    headline = spec["headline"]
    if spec["headline_accent"] not in headline:
        raise GateFailure(gate, f"headline_accent {spec['headline_accent']!r} must be copied "
                          f"exactly from the headline {headline!r}")

    # A number on the card must be one the code really has: a port, a CIDR,
    # a TLS version. Anything else is an invented statistic.
    code = code_numbers(bad_tf + "\n" + good_tf)
    texts = {f: spec[f] for f in CARD_TEXT if spec.get(f)}
    texts.update({f"steps[{i}]": t for i, t in enumerate(spec.get("steps") or [])})
    for field, text in texts.items():
        for raw in _DIGIT_TOKEN.findall(text):
            token = _strip_token(raw).lower()
            if token and token not in code and token not in TECH_NAMES:
                raise GateFailure(gate, f"{field} has the number {raw!r}, which is not in "
                                  "the Terraform; only numbers from the code may appear")
    for field in ("headline", "bubble_bad", "bubble_good"):
        if spec.get(field) and STOCK_OPENERS.match(spec[field].strip()):
            raise GateFailure(gate, f"{field} opens with a stock word: {spec[field][:40]!r}")

    if layout == "inside":
        _check_value_table(spec, source_code)

    words = _words(headline, 3)
    for other in recent_headlines:
        if other and _words(other, 3) == words:
            raise GateFailure(gate, f"headline starts like a recent post's ({other!r}); "
                              "open with different words")


def _check_value_table(spec: dict, source_code: str) -> None:
    """Every value is evidenced: Checkov ran it (code_diff, G4/G5), or the
    check's source (with its bases) contains it. Otherwise the model is
    guessing, which no repair can fix: UNKNOWN, next rule."""
    gate = "G7b cartoon"
    proven = {}
    for line in spec["code_diff"]:
        value = _value_of(line[2:])
        if value:
            proven.setdefault(value, "FAIL" if line[0] == "-" else "PASS")
    source = source_code.lower()
    for row in spec["value_table"]:
        value = row["value"].strip().strip("[]").strip().strip('"').lower()
        if value in proven:
            if row["result"] != proven[value]:
                raise GateFailure(gate, f"value_table says {row['value']!r} -> {row['result']}, "
                                  f"but Checkov showed it {proven[value]}s")
        elif not value or value not in source:
            raise GateFailure(gate, f"UNKNOWN: value_table value {row['value']!r} is neither in "
                              "code_diff nor in the check's source code", repairable=False)
