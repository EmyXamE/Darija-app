from flask import Flask, jsonify, request, render_template, send_file, abort
import json, os, random, time, threading, unicodedata, re, hashlib, shutil, datetime

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE_DIR, "data"))
LEGACY_FILE = os.path.join(BASE_DIR, "words.json")  # ancien fichier darija (jamais modifié)

# ── Configuration des langues ─────────────────────────────────────────────
# Chaque langue a son propre fichier, ses propres catégories et ses propres réglages.
# "Tout" / "All" n'est pas une catégorie stockée : c'est « tous les mots, classés ou non ».
LANGS = {
    "darija": {
        "name": "Darija marocain",
        "short": "Darija",
        "all_label": "Tout",
        "categories": [
            {"id": "verbs", "label": "Verbes"},
            {"id": "vocab", "label": "Vocabulaire"},
        ],
    },
    "english": {
        "name": "Anglais",
        "short": "English",
        "all_label": "All",
        "categories": [
            {"id": "verbs", "label": "Verbs"},
            {"id": "phrasal", "label": "Phrasal verbs"},
            {"id": "vocab", "label": "Vocabulary"},
        ],
    },
}

_lock = threading.Lock()


def lang_or_404(lang):
    if lang not in LANGS:
        abort(404)
    return LANGS[lang]


def path_for(lang):
    return os.path.join(DATA_DIR, f"{lang}.json")


def cat_ids(lang):
    return {c["id"] for c in LANGS[lang]["categories"]}


def clean_cats(lang, cats):
    """Ne garde que les catégories valides de CETTE langue (sans doublons)."""
    valid = cat_ids(lang)
    out = []
    for c in cats or []:
        if c in valid and c not in out:
            out.append(c)
    return out


def empty_data():
    return {"words": [], "settings": {"daily": 20}}


def migrate_legacy():
    """Premier lancement : words.json -> data/darija.json (aucun mot perdu, scores conservés)."""
    with open(LEGACY_FILE, "r", encoding="utf-8") as f:
        old = json.load(f)
    words = []
    for w in old.get("words", []):
        words.append({
            "id": w["id"],
            "fr": w["fr"],
            "tr": w.get("tr", w.get("darija", "")),
            "score": w.get("score", 0),
            "categories": clean_cats("darija", w.get("categories", [])),
        })
    return {"words": words, "settings": old.get("settings", {"daily": 20})}


def migrate_source(source):
    """Convert a categorized export into the canonical darija data shape."""
    words = []
    for w in source.get("words", []):
        words.append({
            "id": w["id"],
            "fr": w["fr"],
            "tr": w.get("tr", w.get("darija", "")),
            "score": w.get("score", 0),
            "categories": clean_cats("darija", w.get("categories", [])),
        })
    return {"words": words, "settings": source.get("settings", {"daily": 20})}


def category_source():
    """Optional categorized export next to app.py; BASE_DIR works regardless of cwd."""
    for name in ("darija-categories.json", "darija.json", "words.json"):
        candidate = os.path.join(BASE_DIR, name)
        if os.path.isfile(candidate):
            try:
                with open(candidate, "r", encoding="utf-8") as f:
                    source = json.load(f)
                if any(clean_cats("darija", w.get("categories", [])) for w in source.get("words", [])):
                    return candidate, source
            except (OSError, ValueError, TypeError):
                continue
    return None, None


def apply_darija_categories(data):
    """Overlay only categories from the supplied export; keep words, scores, settings and progress."""
    source_path, source = category_source()
    if not source_path:
        return False
    with open(source_path, "rb") as f:
        fingerprint = hashlib.sha256(f.read()).hexdigest()
    marker_path = os.path.join(DATA_DIR, ".darija-categories-applied.json")
    try:
        with open(marker_path, "r", encoding="utf-8") as f:
            if json.load(f).get("sha256") == fingerprint:
                return False
    except (OSError, ValueError, TypeError):
        pass

    # Match by stable id first, then by normalized French/transliteration pair.
    by_id, by_pair = {}, {}
    for w in source.get("words", []):
        cats = clean_cats("darija", w.get("categories", []))
        if not cats:
            continue
        if w.get("id") is not None:
            by_id[str(w["id"])] = cats
        fr, tr = w.get("fr", ""), w.get("tr", w.get("darija", ""))
        if fr and tr:
            by_pair[(norm(str(fr)), norm(str(tr)))] = cats

    changed = False
    matched = 0
    existing_ids = {str(w.get("id")) for w in data["words"]}
    # Add words present in the export but absent from an existing deployment's
    # data file. Existing records are never replaced, so server-side scores and
    # edits remain intact; new records keep their exported IDs, text and score.
    for source_word in source.get("words", []):
        if str(source_word.get("id")) not in existing_ids:
            added = dict(source_word)
            added["categories"] = clean_cats("darija", source_word.get("categories", []))
            data["words"].append(added)
            existing_ids.add(str(source_word.get("id")))
            changed = True
    for w in data["words"]:
        cats = by_id.get(str(w.get("id")))
        if cats is None:
            cats = by_pair.get((norm(str(w.get("fr", ""))), norm(str(w.get("tr", w.get("darija", ""))))))
        if cats:
            matched += 1
            merged = list(w.get("categories", []))
            for cat in cats:
                if cat not in merged:
                    merged.append(cat)
            if merged != w.get("categories", []):
                w["categories"] = merged
                changed = True

    if changed:
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        target = path_for("darija")
        backup = target + ".pre-categories-" + stamp + ".bak"
        shutil.copy2(target, backup)
        save("darija", data)
    os.makedirs(DATA_DIR, exist_ok=True)
    marker_tmp = marker_path + ".tmp"
    with open(marker_tmp, "w", encoding="utf-8") as f:
        json.dump({"sha256": fingerprint, "source": os.path.basename(source_path), "matched": matched}, f)
    os.replace(marker_tmp, marker_path)
    return changed


def load(lang):
    p = path_for(lang)
    if not os.path.exists(p):
        os.makedirs(DATA_DIR, exist_ok=True)
        if lang == "darija":
            # Prefer the categorized export: it may be newer than a legacy words.json,
            # and carries the stable IDs, categories, and latest exported scores.
            source_path, source = category_source()
            if source_path:
                data = migrate_source(source)
            elif os.path.exists(LEGACY_FILE):
                data = migrate_legacy()
            else:
                data = empty_data()
        else:
            data = empty_data()
        save(lang, data)
    else:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
    data.setdefault("words", [])
    data.setdefault("settings", {"daily": 20})
    for w in data["words"]:
        w.setdefault("categories", [])
        w.setdefault("score", 0)
    if lang == "darija":
        apply_darija_categories(data)
    return data


def save(lang, data):
    """Écriture atomique : le fichier n'est jamais laissé à moitié écrit."""
    os.makedirs(DATA_DIR, exist_ok=True)
    p = path_for(lang)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def new_id(words):
    return max([w["id"] for w in words] + [int(time.time() * 1000)]) + 1


def norm(s):
    s = unicodedata.normalize("NFD", s.lower().strip())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s)


def payload(lang, data):
    cfg = LANGS[lang]
    return {
        "lang": lang,
        "name": cfg["name"],
        "short": cfg["short"],
        "all_label": cfg["all_label"],
        "categories": cfg["categories"],
        "words": data["words"],
        "settings": data["settings"],
    }


# ── Pages ────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")


# ── API (une série de routes par langue) ─────────────────────────────────
@app.route("/api/<lang>/words", methods=["GET"])
def get_words(lang):
    lang_or_404(lang)
    with _lock:
        return jsonify(payload(lang, load(lang)))


@app.route("/api/<lang>/words", methods=["POST"])
def add_word(lang):
    lang_or_404(lang)
    body = request.json or {}
    fr, tr = (body.get("fr") or "").strip(), (body.get("tr") or "").strip()
    if not fr or not tr:
        return jsonify({"error": "fr et tr requis"}), 400
    with _lock:
        data = load(lang)
        word = {
            "id": new_id(data["words"]),
            "fr": fr,
            "tr": tr,
            "score": 0,
            "categories": clean_cats(lang, body.get("categories")),
        }
        data["words"].append(word)
        save(lang, data)
    return jsonify(word), 201


@app.route("/api/<lang>/words/<int:wid>", methods=["PATCH"])
def patch_word(lang, wid):
    lang_or_404(lang)
    body = request.json or {}
    with _lock:
        data = load(lang)
        for w in data["words"]:
            if w["id"] == wid:
                if "categories" in body:
                    w["categories"] = clean_cats(lang, body["categories"])
                if body.get("fr", "").strip():
                    w["fr"] = body["fr"].strip()
                if body.get("tr", "").strip():
                    w["tr"] = body["tr"].strip()
                save(lang, data)
                return jsonify(w)
    return jsonify({"error": "introuvable"}), 404


@app.route("/api/<lang>/words/<int:wid>", methods=["DELETE"])
def delete_word(lang, wid):
    lang_or_404(lang)
    with _lock:
        data = load(lang)
        data["words"] = [w for w in data["words"] if w["id"] != wid]
        save(lang, data)
    return jsonify({"ok": True})


@app.route("/api/<lang>/categorize", methods=["POST"])
def categorize(lang):
    """Classement en masse : ajoute et/ou retire des catégories sur plusieurs mots d'un coup."""
    lang_or_404(lang)
    body = request.json or {}
    ids = set(body.get("ids", []))
    add = clean_cats(lang, body.get("add"))
    remove = set(clean_cats(lang, body.get("remove")))
    changed = {}
    with _lock:
        data = load(lang)
        for w in data["words"]:
            if w["id"] in ids:
                cats = [c for c in w["categories"] if c not in remove]
                for c in add:
                    if c not in cats:
                        cats.append(c)
                if cats != w["categories"]:
                    w["categories"] = cats
                changed[w["id"]] = cats
        save(lang, data)
    return jsonify({"changed": changed})


@app.route("/api/<lang>/import", methods=["POST"])
def import_words(lang):
    """Collage de lignes « français <TAB> traduction » (ou « français ; traduction »)."""
    lang_or_404(lang)
    body = request.json or {}
    cats = clean_cats(lang, body.get("categories"))
    added, skipped, invalid = [], 0, 0
    with _lock:
        data = load(lang)
        known = {(norm(w["fr"]), norm(w["tr"])) for w in data["words"]}
        for line in (body.get("text") or "").splitlines():
            line = line.strip()
            if not line:
                continue
            sep = "\t" if "\t" in line else (";" if ";" in line else None)
            if not sep:
                invalid += 1
                continue
            fr, tr = [x.strip() for x in line.split(sep, 1)]
            if not fr or not tr:
                invalid += 1
                continue
            key = (norm(fr), norm(tr))
            if key in known:
                skipped += 1
                continue
            known.add(key)
            w = {"id": new_id(data["words"]), "fr": fr, "tr": tr, "score": 0, "categories": list(cats)}
            data["words"].append(w)
            added.append(w)
        save(lang, data)
    return jsonify({"added": added, "skipped": skipped, "invalid": invalid})


@app.route("/api/<lang>/session", methods=["POST"])
def get_session(lang):
    """Tire au hasard parmi les mots des catégories choisies. 'all' = tous les mots."""
    lang_or_404(lang)
    body = request.json or {}
    count = max(1, min(100, int(body.get("count", 20))))
    wanted = [c for c in body.get("categories", ["all"])]
    with _lock:
        words = load(lang)["words"]
    if "all" in wanted or not wanted:
        pool = words
    else:
        wanted = set(clean_cats(lang, wanted))
        pool = [w for w in words if wanted & set(w.get("categories", []))]
    sample = random.sample(pool, min(count, len(pool)))
    return jsonify({"words": sample, "pool": len(pool)})


@app.route("/api/<lang>/score", methods=["POST"])
def update_score(lang):
    lang_or_404(lang)
    body = request.json or {}
    with _lock:
        data = load(lang)
        for w in data["words"]:
            if w["id"] == body.get("id"):
                w["score"] = w.get("score", 0) + (1 if body.get("knew") else -1)
                break
        save(lang, data)
    return jsonify({"ok": True})


@app.route("/api/<lang>/settings", methods=["POST"])
def update_settings(lang):
    lang_or_404(lang)
    body = request.json or {}
    with _lock:
        data = load(lang)
        if "daily" in body:
            data["settings"]["daily"] = max(1, min(100, int(body["daily"])))
        save(lang, data)
    return jsonify(data["settings"])


@app.route("/api/<lang>/export")
def export(lang):
    """Télécharge le fichier de données de la langue (pratique pour le mettre sur GitHub)."""
    lang_or_404(lang)
    with _lock:
        load(lang)
    return send_file(path_for(lang), as_attachment=True, download_name=f"{lang}.json")


if __name__ == "__main__":
    import socket
    try:
        local_ip = socket.gethostbyname(socket.gethostname())
    except Exception:
        local_ip = "127.0.0.1"
    print("\n" + "=" * 50)
    print("  Application de flashcards démarrée !")
    print("=" * 50)
    print("  Ordinateur : http://localhost:5000")
    print(f"  Téléphone  : http://{local_ip}:5000")
    print("  (Ton téléphone doit être sur le même Wi-Fi)")
    print("=" * 50)
    if not os.path.exists(path_for("darija")) and not os.path.exists(LEGACY_FILE):
        print("  ATTENTION : aucun dictionnaire darija trouvé (ni data/darija.json ni words.json).")
        print("  Copie ton words.json à côté de app.py pour récupérer tes mots.")
    print()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
