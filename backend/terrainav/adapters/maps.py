"""The only HTTP boundary for elevation, geocoding and satellite imagery."""

from http.client import HTTPException
import json
import logging
import ssl
from urllib.parse import quote
from urllib.request import Request, urlopen


_TLS = ssl.create_default_context()
_NETWORK_ERRORS = (OSError, HTTPException, ValueError)


def _get(url, timeout):
    request = Request(url, headers={"User-Agent": "TerraiNav/1.0"})
    with urlopen(request, timeout=timeout, context=_TLS) as response:
        if response.headers.get("blank-tile", "").lower() == "true":
            raise OSError("服务报告该瓦片无影像")
        return response.read()


def inspection_tile(zoom, x, y):
    url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{zoom}/{y}/{x}"
    try:
        return _get(url, timeout=15)
    except HTTPException as exc:
        raise OSError("瓦片传输中断") from exc


def fetch_elevations(points):
    """Return one value per input position. Never slide later batches into a gap."""
    results = []
    for i in range(0, len(points), 100):
        batch = points[i:i + 100]
        lats = ",".join(f"{p[0]:.6f}" for p in batch)
        lons = ",".join(f"{p[1]:.6f}" for p in batch)
        url = f"https://api.open-meteo.com/v1/elevation?latitude={lats}&longitude={lons}"
        try:
            data = json.loads(_get(url, timeout=30))
        except _NETWORK_ERRORS as exc:
            logging.warning("高程获取失败 (%s)", type(exc).__name__)
            return None
        values = data.get("elevation") if isinstance(data, dict) else None
        if not isinstance(values, list) or len(values) != len(batch):
            return None
        results.extend(values)
    return results


def _places(data, query):
    if isinstance(data, list):
        for item in data[:3]:
            yield item["lat"], item["lon"], item.get("display_name", query)
    elif "results" in data:
        for item in data["results"][:3]:
            yield item["latitude"], item["longitude"], f"{item.get('name', query)}, {item.get('country', '')}"
    elif "features" in data:
        for feature in data["features"][:3]:
            lon, lat = feature["geometry"]["coordinates"][:2]
            props = feature.get("properties", {})
            yield lat, lon, f"{props.get('name', query)}, {props.get('country', '')}"


def geocode(query):
    term = quote(query, safe="")
    for url in (f"https://geocoding-api.open-meteo.com/v1/search?name={term}&count=3&language=en",
                f"https://photon.komoot.io/api/?q={term}&limit=3"):
        try:
            data = json.loads(_get(url, timeout=8))
            locations = []
            for lat, lon, name in _places(data, query):
                lat, lon = float(lat), float(lon)
                if -90 <= lat <= 90 and -180 <= lon <= 180:
                    locations.append(dict(lat=lat, lon=lon, display_name=str(name).strip(", ")))
            if locations:
                return locations
        except _NETWORK_ERRORS + (KeyError, TypeError, AttributeError, OverflowError):
            continue
    return []
