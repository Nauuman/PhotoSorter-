"""Label every file with Claude Code running headless in the background.

  python scripts/label_claude.py            # all batches (resumes where it stopped)
  python scripts/label_claude.py --only 1   # just the first batch, to test

Uses the `claude` command you already have (your Claude plan, no API key).
Contact sheets of 30 previews are grouped 3 per batch (about 90 files) and up to 4
batches run at once. Each batch's answer is saved to work/labels/claude_NN.json,
so the dashboard can show progress and fly those photos into their folders.
"""
import glob, json, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, os.path.dirname(__file__))
from common import DATA, LABELS, WORK, categories, load, save

SHEETS_PER_BATCH = 3
# 2 at a time by default: a whole camera roll is dozens of batches, and firing
# 4 Claude calls at once makes a normal plan rate-limit. Raise with CLAUDE_WORKERS.
WORKERS = int(os.environ.get("CLAUDE_WORKERS", 2))
MODEL = os.environ.get("CLAUDE_MODEL", "sonnet")


def extract_json(text):
    """Pull a {id: key} object out of Claude's reply, tolerant of code fences,
    surrounding prose, and answers cut off mid-object (keep the complete pairs)."""
    text = re.sub(r"```[a-z]*", "", text or "")
    a, b = text.find("{"), text.rfind("}")
    if a != -1 and b != -1 and b > a:
        try:
            return json.loads(text[a:b + 1])
        except ValueError:
            pass
    # Salvage: grab every complete "id": "key" pair, even from a truncated reply.
    return dict(re.findall(r'"(\d+)"\s*:\s*"([A-Za-z0-9_]+)"', text))

claude = shutil.which("claude")
if not claude:
    sys.exit("The `claude` command was not found. Install Claude Code from claude.com/claude-code.")

sheet_dir = os.path.join(WORK, "sheets")
if not glob.glob(os.path.join(sheet_dir, "sheet_*.jpg")):
    subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "sheets.py")], check=True)
# Sort by the sheet NUMBER, not the filename text: a plain string sort puts
# sheet_100 before sheet_99, scrambling which ids land in each batch for any
# library over ~3000 files (100+ sheets). This is what made high-numbered
# batches fail — the labels came back correct but were checked against the
# wrong ids. ids_in() below relies on this order.
sheets = sorted(glob.glob(os.path.join(sheet_dir, "sheet_*.jpg")),
                key=lambda p: int(re.search(r"sheet_(\d+)", p).group(1)))
inv = load(os.path.join(DATA, "inventory.json"))
cats = categories()
os.makedirs(LABELS, exist_ok=True)

folders = "\n".join(f"- {c['key']} ({c['kind']}): {c['rule']}" for c in cats)
batches = [sheets[i:i + SHEETS_PER_BATCH] for i in range(0, len(sheets), SHEETS_PER_BATCH)]
if "--only" in sys.argv:
    batches = batches[:int(sys.argv[sys.argv.index("--only") + 1])]


def ids_in(batch):
    first = int(re.search(r"sheet_(\d+)", batch[0]).group(1)) * 30
    last = (int(re.search(r"sheet_(\d+)", batch[-1]).group(1)) + 1) * 30
    return [str(r["id"]) for r in inv[first:last]]


# Every id already labelled in a previous run (across all batch files). A label
# saved earlier is always correct (the model saw that image), so a batch whose
# ids are all already covered is skipped. This resumes after a stopped run and
# only re-labels the files that are still missing.
already = set()
for _f in glob.glob(os.path.join(LABELS, "*.json")):
    already |= set(load(_f, {}))


def run(n, batch):
    out = os.path.join(LABELS, f"claude_{n:02d}.json")
    want = ids_in(batch)
    if set(want) <= already:  # every file in this batch is already labelled
        return n, len(want), 0.0, "cached"
    prompt = (
        "You sort a camera roll into folders. These are the folders, as key (kind): what goes in it\n"
        f"{folders}\n\n"
        "Use the Read tool to look at each of these contact sheet images:\n" + "\n".join(batch) + "\n\n"
        "Each sheet shows up to 30 square previews, each tagged in yellow with a number (its id). "
        "A tag with VIDEO is a video and must get a (video) folder. Every other tile is a photo and must get a "
        "(photo) folder. PNG usually means a screenshot. Give every id you see exactly one folder key from the list.\n\n"
        "Reply with only a JSON object mapping id to folder key, like {\"12\": \"food\", \"13\": \"selfies\"}. No other text.")
    want_set = set(want)
    valid = {c["key"] for c in cats}
    t0, why, best, cost = time.time(), "", {}, 0.0
    for attempt in range(4):  # Claude sometimes answers early (busy, rate limit): wait and ask again
        if attempt:
            time.sleep(8 * attempt)
        try:
            r = subprocess.run([claude, "-p", prompt, "--model", MODEL, "--allowedTools", "Read", "--strict-mcp-config",
                                "--setting-sources", "project", "--no-session-persistence", "--output-format", "json"],
                               cwd=WORK, capture_output=True, text=True, timeout=900)
        except subprocess.TimeoutExpired:
            why = "took longer than 15 minutes"
            continue
        try:
            res = json.loads(r.stdout)
        except ValueError:
            res = {"result": r.stdout or r.stderr}
        text = str(res.get("result", ""))
        cost = res.get("total_cost_usd", 0) or 0
        parsed = extract_json(text)
        labels = {str(k): v for k, v in parsed.items() if str(k) in want_set and v in valid}
        if len(labels) > len(best):
            best = labels
        if len(labels) >= 0.9 * len(want):  # a good, complete batch
            save(out, labels)
            return n, len(labels), cost, f"{time.time() - t0:.0f}s" + (f", try {attempt + 1}" if attempt else "")
        low = (text + " " + (r.stderr or "")).lower()
        rate_limited = any(w in low for w in ("rate limit", "overloaded", "usage limit", "too many requests", "429"))
        why = " ".join(text.split())[:160] or (r.stderr or "").strip()[:160] or "empty answer"
        with open(os.path.join(WORK, f"claude_failed_{n:02d}.txt"), "w", encoding="utf-8") as f:  # keep the raw answer for debugging
            f.write(r.stdout or r.stderr or "")
        print(f"  batch {n + 1}: try {attempt + 1} got {len(labels)}/{len(want)} labels ({why}), retrying", flush=True)
        if rate_limited:
            time.sleep(20 * (attempt + 1))  # back off harder when the plan is throttling
    # Out of tries: keep whatever good labels we got. The rest of this batch's
    # files simply go to the catch-all folder in apply.py. One flaky batch must
    # never abandon the whole run.
    if best:
        save(out, best)
    return n, len(best), cost, f"partial {len(best)}/{len(want)}"


print(f"Claude is labelling {len(inv)} files in {len(batches)} batches ({WORKERS} at a time, model {MODEL})...", flush=True)
t0, done, cost, partial = time.time(), 0, 0.0, 0
with ThreadPoolExecutor(WORKERS) as ex:
    futs = [ex.submit(run, n, b) for n, b in enumerate(batches)]
    for f in as_completed(futs):
        try:
            n, k, c, how = f.result()
            if how.startswith("partial"):
                partial += 1
            done += 1
            cost += c
            print(f"PROGRESS {done} {len(batches)}", flush=True)
            print(f"  batch {done}/{len(batches)} done: {k} files ({how})", flush=True)
        except Exception as e:  # unexpected crash in a batch: log it, keep going
            done += 1
            print(f"  batch error (skipped): {e}", flush=True)

labelled = set()
for f in glob.glob(os.path.join(LABELS, "*.json")):
    labelled |= set(load(f, {}))
missing = len(inv) - len(labelled & {str(r["id"]) for r in inv})
print(f"Done in {time.time() - t0:.0f}s: {len(inv) - missing} labelled, {missing} unlabelled"
      + (f" ({partial} batches came back partial)" if partial else "")
      + (". The unlabelled files go to the catch-all folder; run again to try them." if missing else ""), flush=True)
# Always succeed: apply.py sends any unlabelled files to the catch-all folder so
# the sort finishes. Re-running resumes and fills the gaps (finished batches cached).
sys.exit(0)
