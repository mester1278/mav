import time
import threading
import sqlite3
import io
import requests
from flask import Flask, jsonify, render_template, send_file

app = Flask(__name__)

cached_trains = []
last_updated = "Még nincs adat"

MAV_URL = "https://vonatinfo.mav.hu/map.aspx/getData"
PAYLOAD = {
    "a": "TRAINS",
    "jo": {"pre": True, "history": False, "id": False}
}
HEADERS = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}

def fetch_mav_data():
    """Háttérszál a MÁV adatok folyamatos lekéréséhez."""
    global cached_trains, last_updated
    while True:
        try:
            response = requests.post(MAV_URL, json=PAYLOAD, headers=HEADERS, timeout=10)
            if response.status_code == 200:
                data = response.json()
                raw_trains = data.get("d", {}).get("result", {}).get("Trains", {}).get("Train", [])
                
                cleaned = []
                for t in raw_trains:
                    lat, lon = t.get("@Lat"), t.get("@Lon")
                    if lat and lon:
                        cleaned.append({
                            "number": t.get("@TrainNumber", "N/A"),
                            "relation": t.get("@Relation", "Ismeretlen"),
                            "delay": int(t.get("@Delay", 0)),
                            "lat": float(lat),
                            "lon": float(lon),
                            "operator": t.get("@Menetvonal", "MAV")
                        })
                cached_trains = cleaned
                last_updated = time.strftime("%H:%M:%S")
        except Exception as e:
            print(f"Hiba: {e}")
        time.sleep(10)

# ÚJ: Végpont a .mbtiles fájlból kiszedett térkép-csempékhez
@app.route("/tile/<int:z>/<int:x>/<int:y>")
def get_tile(z, x, y):
    try:
        conn = sqlite3.connect("map.mbtiles")
        cursor = conn.cursor()
        # Az MBTiles szabvány miatt az Y koordinátát sokszor át kell fordítani (TMS -> XYZ)
        y_tms = (1 << z) - 1 - y
        
        cursor.execute(
            "SELECT tile_data FROM tiles WHERE zoom_level = ? AND tile_column = ? AND tile_row = ?",
            (z, x, y_tms)
        )
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return send_file(io.BytesIO(row[0]), mimetype="image/png")
    except Exception as e:
        print(f"Térkép hiba: {e}")
    
    return "", 404

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/trains")
def get_trains():
    return jsonify({"updated": last_updated, "count": len(cached_trains), "trains": cached_trains})

if __name__ == "__main__":
    updater_thread = threading.Thread(target=fetch_mav_data, daemon=True)
    updater_thread.start()
    app.run(debug=False, host="0.0.0.0", port=5000)