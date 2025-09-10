import requests
import time
import json
import logging
import psycopg2
import os
from dotenv import load_dotenv
from datetime import datetime, timezone

load_dotenv()

# API tokens
AQICN_TOKEN = os.getenv("AQICN_TOKEN")
OWM_KEY = os.getenv("OWM_KEY")

# PostgreSQL connection
DB_CONFIG = {
    "dbname": os.getenv("DB_NAME"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "host": os.getenv("DB_HOST"),
    "port": int(os.getenv("DB_PORT", 5432))
}

def fetch_aqicn(lat, lon):
    url = f"https://api.waqi.info/feed/geo:{lat};{lon}/?token={AQICN_TOKEN}"
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    return r.json()

def fetch_owm(lat, lon):
    url = f"https://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lon}&appid={OWM_KEY}&units=metric"
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    return r.json()

def parse_and_merge(aq, ow, city, lat, lon):
    # AQICN
    aqi = aq.get("data", {}).get("aqi")
    iaqi = aq.get("data", {}).get("iaqi", {})
    pm25 = iaqi.get("pm25", {}).get("v")
    pm10 = iaqi.get("pm10", {}).get("v")
    o3   = iaqi.get("o3", {}).get("v")
    no2  = iaqi.get("no2", {}).get("v")
    so2  = iaqi.get("so2", {}).get("v")
    co   = iaqi.get("co", {}).get("v")

    # OWM (current weather fields)
    temp_c = ow.get("main", {}).get("temp")
    humidity = ow.get("main", {}).get("humidity")
    pressure = ow.get("main", {}).get("pressure")
    wind_speed = ow.get("wind", {}).get("speed")
    wind_deg = ow.get("wind", {}).get("deg")
    clouds = ow.get("clouds", {}).get("all")
    visibility = ow.get("visibility")
    rain_1h = ow.get("rain", {}).get("1h")

    ts_utc = datetime.fromtimestamp(ow.get("dt", time.time()), tz=timezone.utc)
    ts_local = datetime.fromtimestamp(ow.get("dt", time.time()))

    record = {
        "city": city,
        "lat": lat,
        "lon": lon,
        "timestamp_utc": ts_utc,
        "local_timestamp": ts_local,
        "source": "aqicn+owm",
        "aqi": aqi,
        "pm25": pm25,
        "pm10": pm10,
        "o3": o3,
        "no2": no2,
        "so2": so2,
        "co": co,
        "temp_c": temp_c,
        "humidity_pct": humidity,
        "pressure_hpa": pressure,
        "wind_speed_mps": wind_speed,
        "wind_deg": wind_deg,
        "rain_1h_mm": rain_1h,
        "clouds_pct": clouds,
        "visibility_m": visibility,
        "fetched_at": datetime.now(timezone.utc)
    }
    return record

def store_record(record):
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()
    insert_sql = """
        INSERT INTO hourly_aqi_weather (
            city, lat, lon, timestamp_utc, local_timestamp, source,
            aqi, pm25, pm10, o3, no2, so2, co,
            temp_c, humidity_pct, pressure_hpa,
            wind_speed_mps, wind_deg, rain_1h_mm,
            clouds_pct, visibility_m, fetched_at
        ) VALUES (
            %(city)s, %(lat)s, %(lon)s, %(timestamp_utc)s, %(local_timestamp)s, %(source)s,
            %(aqi)s, %(pm25)s, %(pm10)s, %(o3)s, %(no2)s, %(so2)s, %(co)s,
            %(temp_c)s, %(humidity_pct)s, %(pressure_hpa)s,
            %(wind_speed_mps)s, %(wind_deg)s, %(rain_1h_mm)s,
            %(clouds_pct)s, %(visibility_m)s, %(fetched_at)s
        )
    """
    cur.execute(insert_sql, record)
    conn.commit()
    cur.close()
    conn.close()

def run_once(lat, lon, city):
    try:
        aq = fetch_aqicn(lat, lon)
        ow = fetch_owm(lat, lon)
        rec = parse_and_merge(aq, ow, city, lat, lon)
        print(json.dumps(rec, ensure_ascii=False, indent=2, default=str))
        store_record(rec)
    except requests.HTTPError as e:
        logging.error("HTTP error %s", e)
    except Exception as e:
        logging.exception("Unexpected error")

if __name__ == "__main__":
    cities = [
        ("Hanoi", 21.0285, 105.8542),
        ("Ho Chi Minh City", 10.7769, 106.7009),
        ("Da Nang", 16.0678, 108.2208),
        ("Singapore", 1.3521, 103.8198)
    ]
    for city, lat, lon in cities:
        run_once(lat, lon, city)
        time.sleep(2)  # tránh gọi API quá nhanh
