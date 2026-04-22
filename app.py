from flask import Flask, jsonify, request, render_template, send_from_directory
import json, os, random
from datetime import date

app = Flask(__name__)
DATA_FILE = os.path.join(os.path.dirname(__file__), "words.json")

def load():
    if not os.path.exists(DATA_FILE):
        return {"words": [], "settings": {"daily": 20}}
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/words", methods=["GET"])
def get_words():
    return jsonify(load())

@app.route("/api/words", methods=["POST"])
def add_word():
    body = request.json
    data = load()
    word = {
        "id": int(__import__("time").time() * 1000),
        "fr": body["fr"].strip(),
        "darija": body["darija"].strip(),
        "score": 0
    }
    data["words"].append(word)
    save(data)
    return jsonify(word), 201

@app.route("/api/words/<int:wid>", methods=["DELETE"])
def delete_word(wid):
    data = load()
    data["words"] = [w for w in data["words"] if w["id"] != wid]
    save(data)
    return jsonify({"ok": True})

@app.route("/api/session", methods=["POST"])
def get_session():
    body = request.json
    count = int(body.get("count", 20))
    data = load()
    words = data["words"]
    if not words:
        return jsonify([])
    sample = random.sample(words, min(count, len(words)))
    return jsonify(sample)

@app.route("/api/score", methods=["POST"])
def update_score():
    body = request.json
    data = load()
    for w in data["words"]:
        if w["id"] == body["id"]:
            w["score"] = w.get("score", 0) + (1 if body["knew"] else -1)
            break
    save(data)
    return jsonify({"ok": True})

@app.route("/api/settings", methods=["POST"])
def update_settings():
    body = request.json
    data = load()
    data["settings"].update(body)
    save(data)
    return jsonify(data["settings"])

if __name__ == "__main__":
    import socket
    hostname = socket.gethostname()
    try:
        local_ip = socket.gethostbyname(hostname)
    except:
        local_ip = "127.0.0.1"
    print("\n" + "="*50)
    print("  Application Darija démarrée !")
    print("="*50)
    print(f"  Ordinateur : http://localhost:5000")
    print(f"  Téléphone  : http://{local_ip}:5000")
    print("  (Ton téléphone doit être sur le même Wi-Fi)")
    print("="*50 + "\n")
    app.run(host="0.0.0.0", port=5000, debug=False)
