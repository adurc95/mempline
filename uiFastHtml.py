from fasthtml.common import *
from pathlib import Path
from starlette.responses import FileResponse, Response, JSONResponse
from starlette.requests import Request
import json
import hashlib

# ----------------------------
# config
# ----------------------------
BASE_DIR = Path(__file__).resolve().parent
ALBUM_DIR = Path(r"C:\Users\user\PycharmProjects\memoline\test_album\saba album").resolve()

METRICS_JSON = BASE_DIR / "centrality_metrics_20260424_124653.json"
GRAPH_JSON = BASE_DIR / "graph_20260424_124653.json"
TAGS_JSON = BASE_DIR / "image_tags.json"

TOP_N = 5
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

# ----------------------------
# helpers
# ----------------------------
def normalize_filename(value) -> str:
    if value is None:
        return ""
    s = str(value).strip().replace("\\", "/")
    return Path(s).name.strip()

def safe_score(value) -> float:
    try:
        return float(value)
    except Exception:
        return 0.0

def make_image_hash(path: Path) -> str:
    raw = str(path.resolve()).replace("\\", "/").lower()
    return hashlib.md5(raw.encode("utf-8")).hexdigest()

def load_tags():
    if TAGS_JSON.exists():
        try:
            data = json.loads(TAGS_JSON.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                fixed = {}
                for k, v in data.items():
                    clean_name = normalize_filename(k)
                    if isinstance(v, list):
                        fixed[clean_name] = [str(x).strip() for x in v if str(x).strip()]
                    elif isinstance(v, str):
                        # backward compatibility with old single-tag format
                        val = v.strip()
                        fixed[clean_name] = [val] if val else []
                return fixed
        except Exception:
            return {}
    return {}

def save_tags(tags: dict):
    clean = {}
    for k, vals in tags.items():
        clean_name = normalize_filename(k)
        clean_vals = [str(v).strip() for v in vals if str(v).strip()]
        clean[clean_name] = clean_vals

    TAGS_JSON.write_text(
        json.dumps(clean, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

# ----------------------------
# disk index
# ----------------------------
def build_indexes():
    by_name = {}
    by_hash = {}

    if not ALBUM_DIR.exists():
        print("ALBUM DIR DOES NOT EXIST:", ALBUM_DIR)
        return by_name, by_hash

    for p in ALBUM_DIR.rglob("*"):
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
            clean_name = normalize_filename(p.name)
            key = clean_name.lower()
            image_hash = make_image_hash(p)

            by_name[key] = {
                "name": clean_name,
                "path": p.resolve(),
                "hash": image_hash,
            }
            by_hash[image_hash] = p.resolve()

    print("Album dir:", ALBUM_DIR)
    print("Found image files:", len(by_name))
    print("Sample names:", list(by_name.keys())[:10])

    return by_name, by_hash

IMAGE_BY_NAME, IMAGE_BY_HASH = build_indexes()

# ----------------------------
# ranking data
# ----------------------------
def load_top_images():
    if METRICS_JSON.exists():
        try:
            data = json.loads(METRICS_JSON.read_text(encoding="utf-8"))
            for metric_name in ("eigenvector", "pagerank", "degree", "closeness"):
                metric = data.get(metric_name)
                if isinstance(metric, dict) and metric:
                    ranked = []
                    for fname, score in metric.items():
                        clean = normalize_filename(fname)
                        hit = IMAGE_BY_NAME.get(clean.lower())
                        if hit:
                            ranked.append({
                                "filename": clean,
                                "hash": hit["hash"],
                                "score": safe_score(score),
                                "source": metric_name,
                            })
                    ranked.sort(key=lambda x: (-x["score"], x["filename"].lower()))
                    return ranked[:TOP_N]
        except Exception as e:
            print("Failed reading metrics json:", e)

    if GRAPH_JSON.exists():
        try:
            graph = json.loads(GRAPH_JSON.read_text(encoding="utf-8"))
            ranked = []
            for node in graph.get("nodes", []):
                raw_name = node.get("id") or node.get("name") or node.get("filename")
                clean = normalize_filename(raw_name)
                hit = IMAGE_BY_NAME.get(clean.lower())
                if not hit:
                    continue

                source = "unknown"
                score = 0.0
                for key in ("eigenvector", "pagerank", "degree", "closeness"):
                    if key in node:
                        source = key
                        score = safe_score(node[key])
                        break

                ranked.append({
                    "filename": clean,
                    "hash": hit["hash"],
                    "score": score,
                    "source": source,
                })

            ranked.sort(key=lambda x: (-x["score"], x["filename"].lower()))
            return ranked[:TOP_N]
        except Exception as e:
            print("Failed reading graph json:", e)

    return []

# ----------------------------
# assets
# ----------------------------
CSS = """
:root {
    --bg1: #0b1020;
    --bg2: #121a31;
    --panel: rgba(255,255,255,0.08);
    --panel-border: rgba(255,255,255,0.12);
    --text: #f3f6ff;
    --muted: #b4c0dc;
    --accent: #7c9cff;
    --accent-2: #9d7cff;
    --chip-bg: rgba(124,156,255,0.18);
    --chip-border: rgba(124,156,255,0.4);
    --danger: #ff8a8a;
}

* { box-sizing: border-box; }

body {
    font-family: Inter, Arial, sans-serif;
    margin: 0;
    color: var(--text);
    background:
        radial-gradient(circle at top left, rgba(124,156,255,0.22), transparent 28%),
        radial-gradient(circle at top right, rgba(157,124,255,0.18), transparent 24%),
        linear-gradient(180deg, var(--bg2), var(--bg1));
    min-height: 100vh;
}

.wrap {
    width: min(1500px, 96vw);
    margin: 0 auto;
    padding: 18px 18px 28px;
}

.topbar {
    margin-bottom: 14px;
    padding: 14px 18px;
    border-radius: 22px;
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.08);
    backdrop-filter: blur(12px);
}

.topbar h1 {
    margin: 0 0 6px;
    font-size: 28px;
}

.muted {
    color: var(--muted);
    font-size: 14px;
    margin: 4px 0;
}

.panel {
    background: var(--panel);
    border: 1px solid var(--panel-border);
    border-radius: 28px;
    padding: 18px;
    backdrop-filter: blur(16px);
    box-shadow: 0 12px 40px rgba(0,0,0,0.22);
}

.viewer {
    display: grid;
    grid-template-columns: minmax(620px, 1.7fr) minmax(320px, 0.7fr);
    gap: 18px;
    align-items: stretch;
    min-height: calc(100vh - 180px);
}

.image-panel {
    display: flex;
    flex-direction: column;
    min-height: 100%;
}

.image-stage {
    width: 100%;
    flex: 1;
    min-height: 74vh;
    background:
        linear-gradient(180deg, rgba(255,255,255,0.04), rgba(255,255,255,0.02));
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 24px;
    overflow: hidden;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 14px;
}

.image-stage img {
    width: 100%;
    height: 100%;
    max-height: 82vh;
    object-fit: contain;
    display: block;
    border-radius: 18px;
    background: rgba(255,255,255,0.03);
}

.sidecard {
    display: flex;
    flex-direction: column;
    gap: 14px;
    padding: 4px;
}

.progress-row {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    align-items: center;
}

.badge {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 8px 12px;
    border-radius: 999px;
    background: rgba(124,156,255,0.16);
    border: 1px solid rgba(124,156,255,0.28);
    font-size: 13px;
    color: #e5ecff;
}

.file-name {
    font-size: 24px;
    font-weight: 800;
    line-height: 1.25;
    word-break: break-word;
    margin-top: 2px;
}

.meta-line {
    font-size: 14px;
    color: var(--muted);
}

.score-box {
    padding: 12px 14px;
    border-radius: 16px;
    background: rgba(255,255,255,0.05);
    border: 1px solid rgba(255,255,255,0.08);
}

label {
    font-size: 14px;
    font-weight: 700;
    color: #ecf1ff;
}

.tag-input-row {
    display: flex;
    gap: 10px;
}

input[type=text] {
    width: 100%;
    padding: 13px 14px;
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 14px;
    background: rgba(255,255,255,0.06);
    color: white;
    font-size: 15px;
    outline: none;
}

input[type=text]::placeholder {
    color: #b9c3dd;
}

input[type=text]:focus {
    border-color: rgba(124,156,255,0.7);
    box-shadow: 0 0 0 3px rgba(124,156,255,0.16);
}

.actions {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
}

button {
    border: 0;
    border-radius: 14px;
    padding: 13px 16px;
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    color: white;
    cursor: pointer;
    min-width: 120px;
    font-size: 14px;
    font-weight: 700;
    box-shadow: 0 8px 22px rgba(124,156,255,0.22);
}

button.secondary {
    background: rgba(255,255,255,0.1);
    color: white;
    box-shadow: none;
}

button:disabled {
    opacity: 0.45;
    cursor: not-allowed;
}

.chips-wrap {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    min-height: 42px;
    padding: 4px 0;
}

.chip {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    padding: 10px 12px;
    border-radius: 999px;
    background: var(--chip-bg);
    border: 1px solid var(--chip-border);
    color: #edf2ff;
    font-size: 14px;
    backdrop-filter: blur(6px);
}

.chip-remove {
    width: 24px;
    height: 24px;
    min-width: 24px;
    border-radius: 999px;
    padding: 0;
    margin: 0;
    background: rgba(255,255,255,0.12);
    box-shadow: none;
    font-size: 14px;
    line-height: 1;
}

.status {
    margin: 0 0 16px 0;
    padding: 14px 16px;
    background: rgba(90, 214, 149, 0.12);
    border: 1px solid rgba(90, 214, 149, 0.28);
    border-radius: 16px;
    color: #dbffea;
}

.warn {
    margin: 0 0 16px 0;
    padding: 14px 16px;
    background: rgba(255, 170, 120, 0.12);
    border: 1px solid rgba(255, 170, 120, 0.28);
    border-radius: 16px;
    color: #fff1e7;
}

.hidden {
    display: none !important;
}

.summary-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
    gap: 18px;
    margin-top: 18px;
}

.summary-card {
    background: rgba(255,255,255,0.07);
    border: 1px solid rgba(255,255,255,0.1);
    border-radius: 20px;
    padding: 14px;
    box-shadow: 0 10px 28px rgba(0,0,0,0.18);
}

.summary-thumb {
    width: 100%;
    aspect-ratio: 4 / 5;
    overflow: hidden;
    border-radius: 16px;
    background: rgba(255,255,255,0.04);
    margin-bottom: 12px;
}

.summary-thumb img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
}

.summary-name {
    font-size: 15px;
    font-weight: 800;
    word-break: break-word;
    margin-bottom: 8px;
}

.summary-tags {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    min-height: 24px;
    margin-bottom: 12px;
}

.summary-top-actions {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
}

.empty-tag {
    color: var(--muted);
    font-size: 14px;
}

.progress-bar {
    width: 100%;
    height: 10px;
    border-radius: 999px;
    background: rgba(255,255,255,0.08);
    overflow: hidden;
}

.progress-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, var(--accent), var(--accent-2));
    transition: width 0.2s ease;
}

.helper-card {
    padding: 14px;
    border-radius: 18px;
    background: rgba(255,255,255,0.05);
    border: 1px solid rgba(255,255,255,0.08);
}

@media (max-width: 1100px) {
    .viewer {
        grid-template-columns: 1fr;
        min-height: auto;
    }
    .image-stage {
        min-height: 62vh;
    }
}

@media (max-width: 700px) {
    .wrap {
        width: 100vw;
        padding: 12px;
    }
    .panel {
        padding: 12px;
        border-radius: 18px;
    }
    .image-stage {
        min-height: 52vh;
        padding: 8px;
    }
}
"""

SCRIPT = """
const APP_STATE = {
    images: __IMAGES__,
    tags: __TAGS__,
    currentIndex: 0,
    mode: "review"
};

function normalizeTagsObject(obj) {
    const out = {};
    for (const [key, value] of Object.entries(obj || {})) {
        if (Array.isArray(value)) out[key] = dedupeTags(value);
        else if (typeof value === "string" && value.trim()) out[key] = [value.trim()];
        else out[key] = [];
    }
    return out;
}

APP_STATE.tags = normalizeTagsObject(APP_STATE.tags);

function dedupeTags(tags) {
    const seen = new Set();
    const out = [];
    for (const raw of tags || []) {
        const t = String(raw).trim();
        if (!t) continue;
        const key = t.toLowerCase();
        if (seen.has(key)) continue;
        seen.add(key);
        out.push(t);
    }
    return out;
}

function getCurrentImage() {
    return APP_STATE.images[APP_STATE.currentIndex];
}

function getCurrentTags() {
    const img = getCurrentImage();
    return APP_STATE.tags[img.filename] || [];
}

function saveCurrentTagsToState(tags) {
    const img = getCurrentImage();
    APP_STATE.tags[img.filename] = dedupeTags(tags);
}

function getDraftInput() {
    return document.getElementById("tag-input").value.trim();
}

function addCurrentDraftTag() {
    const input = document.getElementById("tag-input");
    const value = input.value.trim();
    if (!value) return;

    const tags = getCurrentTags().slice();
    tags.push(value);
    saveCurrentTagsToState(tags);
    input.value = "";
    renderTagChips();
    renderCounters();
}

function removeTagAt(index) {
    const tags = getCurrentTags().slice();
    tags.splice(index, 1);
    saveCurrentTagsToState(tags);
    renderTagChips();
    renderCounters();
}

function isAllTagged() {
    return APP_STATE.images.every(img => {
        const value = APP_STATE.tags[img.filename] || [];
        return value.length > 0;
    });
}

function setStatus(message, isWarn=false) {
    const el = document.getElementById("status-box");
    el.textContent = message || "";
    el.className = isWarn ? "warn" : "status";
    if (!message) el.classList.add("hidden");
    else el.classList.remove("hidden");
}

function progressPercent() {
    const completed = APP_STATE.images.filter(x => (APP_STATE.tags[x.filename] || []).length > 0).length;
    return Math.round((completed / APP_STATE.images.length) * 100);
}

function renderCounters() {
    const completed = APP_STATE.images.filter(x => (APP_STATE.tags[x.filename] || []).length > 0).length;
    document.getElementById("completion-text").textContent = `Tagged: ${completed} / ${APP_STATE.images.length}`;
    document.getElementById("progress-fill").style.width = `${progressPercent()}%`;
}

function renderTagChips() {
    const wrap = document.getElementById("chips-wrap");
    wrap.innerHTML = "";

    const tags = getCurrentTags();

    if (!tags.length) {
        const empty = document.createElement("div");
        empty.className = "empty-tag";
        empty.textContent = "No tags added yet.";
        wrap.appendChild(empty);
        return;
    }

    tags.forEach((tag, index) => {
        const chip = document.createElement("div");
        chip.className = "chip";

        const text = document.createElement("span");
        text.textContent = tag;

        const btn = document.createElement("button");
        btn.className = "chip-remove";
        btn.textContent = "×";
        btn.type = "button";
        btn.addEventListener("click", () => removeTagAt(index));

        chip.appendChild(text);
        chip.appendChild(btn);
        wrap.appendChild(chip);
    });
}

function renderReview() {
    APP_STATE.mode = "review";

    const review = document.getElementById("review-screen");
    const summary = document.getElementById("summary-screen");
    review.classList.remove("hidden");
    summary.classList.add("hidden");

    const img = getCurrentImage();
    document.getElementById("main-image").src = `/img/${img.hash}`;
    document.getElementById("main-image").alt = img.filename;
    document.getElementById("file-name").textContent = img.filename;
    document.getElementById("progress-text").textContent = `${APP_STATE.currentIndex + 1} / ${APP_STATE.images.length}`;
    document.getElementById("score-text").textContent = `${img.source} | score: ${img.score.toFixed(6)}`;
    document.getElementById("tag-input").value = "";

    document.getElementById("back-btn").disabled = APP_STATE.currentIndex === 0;

    const nextBtn = document.getElementById("next-btn");
    nextBtn.textContent = APP_STATE.currentIndex === APP_STATE.images.length - 1 ? "Finish review" : "Next";

    renderTagChips();
    renderCounters();
}

function renderSummary() {
    APP_STATE.mode = "summary";

    const review = document.getElementById("review-screen");
    const summary = document.getElementById("summary-screen");
    review.classList.add("hidden");
    summary.classList.remove("hidden");

    const grid = document.getElementById("summary-grid");
    grid.innerHTML = "";

    APP_STATE.images.forEach((img, index) => {
        const card = document.createElement("div");
        card.className = "summary-card";

        const tags = APP_STATE.tags[img.filename] || [];
        const tagsHtml = tags.length
            ? tags.map(tag => `<div class="chip">${escapeHtml(tag)}</div>`).join("")
            : `<div class="empty-tag">(no tags)</div>`;

        card.innerHTML = `
            <div class="summary-thumb">
                <img src="/img/${img.hash}" alt="${escapeHtml(img.filename)}">
            </div>
            <div class="summary-name">${escapeHtml(img.filename)}</div>
            <div class="summary-tags">${tagsHtml}</div>
            <div class="actions">
                <button class="secondary" data-index="${index}" type="button">Edit</button>
            </div>
        `;

        const btn = card.querySelector("button");
        btn.addEventListener("click", () => {
            APP_STATE.currentIndex = index;
            renderReview();
            setStatus(`Editing ${img.filename}`);
        });

        grid.appendChild(card);
    });

    const ready = isAllTagged();
    document.getElementById("save-continue-btn").disabled = !ready;
    document.getElementById("summary-note").textContent = ready
        ? "All images are tagged. You can save and continue."
        : "Some images are still missing tags. Edit them before continuing.";
}

function goNext() {
    const draft = getDraftInput();
    if (draft) addCurrentDraftTag();

    const current = getCurrentImage();
    if (!(APP_STATE.tags[current.filename] || []).length) {
        setStatus("Please add at least one tag before continuing.", true);
        return;
    }

    if (APP_STATE.currentIndex < APP_STATE.images.length - 1) {
        APP_STATE.currentIndex += 1;
        renderReview();
        setStatus("");
    } else {
        renderSummary();
        setStatus("Review complete. Please confirm the tags below.");
    }
}

function goBack() {
    const draft = getDraftInput();
    if (draft) addCurrentDraftTag();

    if (APP_STATE.currentIndex > 0) {
        APP_STATE.currentIndex -= 1;
        renderReview();
        setStatus("");
    }
}

function backToSummary() {
    const draft = getDraftInput();
    if (draft) addCurrentDraftTag();

    renderSummary();
    setStatus("");
}

async function saveAndContinue() {
    const draft = getDraftInput();
    if (draft) addCurrentDraftTag();

    if (!isAllTagged()) {
        setStatus("All images must have at least one tag before saving.", true);
        return;
    }

    const payload = {
        tags: APP_STATE.tags,
        images: APP_STATE.images
    };

    try {
        const res = await fetch("/save-tags", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(payload)
        });

        const data = await res.json();

        if (!res.ok || !data.ok) {
            setStatus(data.error || "Failed to save tags.", true);
            return;
        }

        setStatus("Tags saved. Next step placeholder is ready.");
    } catch (err) {
        setStatus("Failed to save tags.", true);
    }
}

function escapeHtml(value) {
    return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("next-btn").addEventListener("click", goNext);
    document.getElementById("back-btn").addEventListener("click", goBack);
    document.getElementById("summary-back-btn").addEventListener("click", backToSummary);
    document.getElementById("save-continue-btn").addEventListener("click", saveAndContinue);
    document.getElementById("add-tag-btn").addEventListener("click", addCurrentDraftTag);

    document.getElementById("tag-input").addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
            e.preventDefault();
            addCurrentDraftTag();
        }
    });

    renderReview();
});
"""

# ----------------------------
# app
# ----------------------------
app, rt = fast_app(
    hdrs=(NotStr(f"<style>{CSS}</style>"),)
)

# ----------------------------
# routes
# ----------------------------
@rt("/")
def get():
    images = load_top_images()
    tags = load_tags()

    script = SCRIPT.replace("__IMAGES__", json.dumps(images)).replace("__TAGS__", json.dumps(tags))

    return Title("Image Tag Review"), Main(
        Div(
            H1("Representative image tagging"),
            P(f"Album path: {ALBUM_DIR}", cls="muted"),
            P(f"Indexed images found on disk: {len(IMAGE_BY_NAME)}", cls="muted"),
            P("Review one image at a time, add one or more tags, then confirm everything in the summary.", cls="muted"),
            cls="topbar"
        ),

        Div(id="status-box", cls="hidden"),

        Div(
            Div(
                Div(
                    Div(
                        Img(id="main-image"),
                        cls="image-stage"
                    ),
                    cls="image-panel"
                ),
                Div(
                    Div(
                        Div(id="progress-text", cls="badge"),
                        Div(id="completion-text", cls="badge"),
                        cls="progress-row"
                    ),
                    Div(
                        Div(id="progress-fill", cls="progress-fill"),
                        cls="progress-bar"
                    ),
                    Div(id="file-name", cls="file-name"),
                    Div(
                        Div("Centrality info", cls="meta-line"),
                        Div(id="score-text", cls="meta-line"),
                        cls="score-box"
                    ),
                    Div(
                        Label("Add tags"),
                        Div(
                            Input(id="tag-input", type="text", placeholder="Type a tag and press Enter"),
                            Button("Add tag", id="add-tag-btn", type="button"),
                            cls="tag-input-row"
                        ),
                        cls="helper-card"
                    ),
                    Div(
                        Label("Current tags"),
                        Div(id="chips-wrap", cls="chips-wrap"),
                        cls="helper-card"
                    ),
                    Div(
                        Button("Back", id="back-btn", cls="secondary", type="button"),
                        Button("Next", id="next-btn", type="button"),
                        cls="actions"
                    ),
                    cls="sidecard"
                ),
                cls="viewer"
            ),
            cls="panel",
            id="review-screen"
        ),

        Div(
            Div(
                H2("Review summary"),
                P(id="summary-note", cls="muted"),
                Div(
                    Button("Back to review", id="summary-back-btn", cls="secondary", type="button"),
                    Button("Save and continue", id="save-continue-btn", type="button"),
                    cls="summary-top-actions"
                ),
                Div(id="summary-grid", cls="summary-grid"),
                cls="panel"
            ),
            id="summary-screen",
            cls="hidden"
        ),

        NotStr(f"<script>{script}</script>"),
        cls="wrap"
    )

@rt("/img/{image_hash}")
def get(image_hash: str):
    real_path = IMAGE_BY_HASH.get(image_hash)
    if not real_path:
        return Response("Image hash not found", status_code=404)
    return FileResponse(str(real_path))

@rt("/save-tags")
async def post(request: Request):
    try:
        payload = await request.json()
        raw_tags = payload.get("tags", {})
        images = payload.get("images", [])

        allowed = {normalize_filename(img.get("filename", "")) for img in images}
        clean_tags = {}

        for filename, tag_list in raw_tags.items():
            clean_name = normalize_filename(filename)
            if clean_name not in allowed:
                continue

            if isinstance(tag_list, list):
                vals = [str(x).strip() for x in tag_list if str(x).strip()]
            elif isinstance(tag_list, str):
                vals = [tag_list.strip()] if tag_list.strip() else []
            else:
                vals = []

            # dedupe case-insensitive
            seen = set()
            final_vals = []
            for val in vals:
                key = val.lower()
                if key in seen:
                    continue
                seen.add(key)
                final_vals.append(val)

            clean_tags[clean_name] = final_vals

        save_tags(clean_tags)

        return JSONResponse({
            "ok": True,
            "saved_count": len(clean_tags)
        })
    except Exception as e:
        return JSONResponse({
            "ok": False,
            "error": str(e)
        }, status_code=500)

serve()