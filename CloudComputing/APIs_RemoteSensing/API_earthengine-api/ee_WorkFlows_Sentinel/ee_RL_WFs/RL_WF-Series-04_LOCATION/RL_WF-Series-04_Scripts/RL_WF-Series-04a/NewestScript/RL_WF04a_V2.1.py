#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Thu Dec 17 10:33:44 2026
Updated (v2.0) on Fri Dec 18 2026
Updated (v2.1) on Fri Dec 18 2026: console report also saved to a .txt file

@author: bruce-vdb, claude

--------------------------
RL_WF04a_V2.1.py
----------------------------

FIND_EPSG_UTMzone_location-on-worldmaps_v2.1

DEFINE a location by LAT/LON and report its 
    * UTM zone
    * EPSG codes
    * other CRS information,
and optionally open it in Google Maps, Street View or OpenStreetMap.

The report shown on the console (location, CRS information, map links) is also
written to  CRS-data_<LAT>_<LON>.txt  (coordinates with 6 decimals, e.g.
CRS-data_-0.638050_-76.149810.txt), by default on the Desktop
(/home/bruce-vdb/Desktop). Set SAVE_TXT / OUTPUT_DIR below, or use
--no-save / --outdir on the command line.


------------------
QUICK START
-------------------
LOCATION INPUT (any of the three forms)
    1. Coordinates only   : LAT, LON
    2. Place name only    : PLACE   (geocoded with OpenStreetMap Nominatim)
    3. Both               : the coordinates must fall inside / near the place;
                            otherwise the script stops with an error.

Values given on the command line override the USER INPUT block below:

    python FIND_EPSG_UTMzone_location-on-worldmaps_v2.1.py -0.638050 -76.149810
    python FIND_EPSG_UTMzone_location-on-worldmaps_v2.1.py --place "Quito, Ecuador"
    python FIND_EPSG_UTMzone_location-on-worldmaps_v2.1.py -0.2 -78.5 --place "Quito"
    python FIND_EPSG_UTMzone_location-on-worldmaps_v2.1.py -0.2 -78.5 --open 2 --outdir out

Dependencies: standard library only. If pyproj is installed it is used to
cross-check the UTM numbers, to give the official CRS names / areas of use,
and to handle polar (UPS) locations.


"""

import argparse
import contextlib
import io
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

try:  # optional
    from pyproj import CRS, Transformer
    HAVE_PYPROJ = True
except ImportError:  # pragma: no cover
    HAVE_PYPROJ = False


# =============================================================================
# USER INPUT (decimal degrees; South and West are negative)
# Use LAT and LON together, and/or PLACE. Set unused items to None.
# =============================================================================

LAT = 35.203583
LON = -106.313143
PLACE = "Sandia Park, New Mexico"  
#PLACE = None   # if unknown

# Maximum distance (km) allowed between the given LAT/LON and the geocoded
# place before the two are declared mismatched. A point that falls inside the
# place's bounding box (e.g. a country, park or city) is always accepted.
TOLERANCE_KM = 10.0

# Save the console report to CRS-data_<LAT>_<LON>.txt
SAVE_TXT = True
OUTPUT_DIR = "/home/bruce-vdb/Desktop"   # folder for the .txt file (created if
                                         # missing; falls back to the current
                                         # folder if it cannot be written)
# =============================================================================


NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "FIND_latlon-location-worldmaps/2.0 (personal GIS utility)"

# WGS 84 ellipsoid
WGS84_A = 6378137.0
WGS84_F = 1 / 298.257223563
WGS84_E2 = WGS84_F * (2 - WGS84_F)

UTM_K0 = 0.9996
UTM_FALSE_E = 500000.0
UTM_FALSE_N_SOUTH = 10000000.0

LAT_BANDS = "CDEFGHJKLMNPQRSTUVWX"          # 8-degree bands, -80 ... 84
MGRS_COL_SETS = ("ABCDEFGH", "JKLMNPQR", "STUVWXYZ")
MGRS_ROWS = "ABCDEFGHJKLMNPQRSTUV"


class LocationError(Exception):
    """Raised for invalid, unresolvable or mismatched location data."""


class Tee:
    """File-like object that copies everything written to several streams."""

    def __init__(self, *streams):
        self.streams = streams

    def write(self, text):
        for stream in self.streams:
            stream.write(text)
        return len(text)

    def flush(self):
        for stream in self.streams:
            stream.flush()


def save_report(text, lat, lon, outdir):
    """Write the report to CRS-data_<LAT>_<LON>.txt and return its path."""
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, f"CRS-data_{lat:.6f}_{lon:.6f}.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


# =============================================================================
# LOCATION DEFINITION
# =============================================================================

def parse_coords(lat_text, lon_text):
    """Validate decimal-degree coordinates."""
    try:
        lat = float(str(lat_text).strip().rstrip(","))
        lon = float(str(lon_text).strip().rstrip(","))
    except ValueError:
        raise LocationError(
            f"Could not read coordinates as numbers: {lat_text!r}, {lon_text!r}")
    if not -90 <= lat <= 90:
        raise LocationError("Latitude must be between -90 and 90.")
    if not -180 <= lon <= 180:
        raise LocationError("Longitude must be between -180 and 180.")
    return lat, lon


def geocode(place):
    """Look a place name up on Nominatim. Returns dict(lat, lon, name, bbox)."""
    query = urllib.parse.urlencode(
        {"q": place, "format": "jsonv2", "limit": 1})
    request = urllib.request.Request(
        f"{NOMINATIM_URL}?{query}", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            results = json.load(response)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
        raise LocationError(
            f"Could not geocode {place!r} (network or service problem: {err}). "
            "Check your internet connection or give LAT/LON instead.")
    if not results:
        raise LocationError(
            f"Place not found: {place!r}. Try a more specific name "
            "(add the region or country).")
    hit = results[0]
    south, north, west, east = (float(v) for v in hit["boundingbox"])
    return {
        "lat": float(hit["lat"]),
        "lon": float(hit["lon"]),
        "name": hit.get("display_name", place),
        "bbox": (south, north, west, east),
    }


def haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle distance in km."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lon2 - lon1)
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


def check_match(lat, lon, hit, tolerance_km):
    """Raise LocationError if (lat, lon) does not belong to the geocoded place."""
    south, north, west, east = hit["bbox"]
    pad_lat = tolerance_km / 111.0
    pad_lon = pad_lat / max(math.cos(math.radians(lat)), 0.01)
    inside = (south - pad_lat <= lat <= north + pad_lat
              and west - pad_lon <= lon <= east + pad_lon)
    distance = haversine_km(lat, lon, hit["lat"], hit["lon"])
    if inside or distance <= tolerance_km:
        return distance
    raise LocationError(
        "Coordinates and place name do not match.\n"
        f"  Given coordinates : {lat:.6f}, {lon:.6f}\n"
        f"  Place             : {hit['name']}\n"
        f"  Place centre      : {hit['lat']:.6f}, {hit['lon']:.6f} "
        f"({distance:,.1f} km away; limit {tolerance_km:g} km, "
        "and the point lies outside the place's bounding box)")


def resolve_location(lat, lon, place, tolerance_km):
    """Return dict(lat, lon, place_name, source) from any valid combination."""
    have_lat, have_lon = lat is not None, lon is not None
    if have_lat != have_lon:
        raise LocationError("LAT and LON must be given together.")
    have_coords = have_lat and have_lon
    have_place = bool(place and str(place).strip())

    if not have_coords and not have_place:
        raise LocationError("Give LAT and LON, a PLACE name, or both.")

    if have_coords:
        lat, lon = parse_coords(lat, lon)

    if not have_place:
        return {"lat": lat, "lon": lon, "place_name": None,
                "source": "coordinates", "distance_km": None}

    hit = geocode(str(place).strip())
    if not have_coords:
        return {"lat": hit["lat"], "lon": hit["lon"], "place_name": hit["name"],
                "source": "place name (Nominatim; centre of best match)",
                "distance_km": None}

    distance = check_match(lat, lon, hit, tolerance_km)
    return {"lat": lat, "lon": lon, "place_name": hit["name"],
            "source": "coordinates, verified against place name",
            "distance_km": distance}


# =============================================================================
# UTM / CRS
# =============================================================================

def utm_zone(lat, lon):
    """UTM zone number, including the Norway and Svalbard exceptions."""
    zone = int((lon + 180) // 6) % 60 + 1
    if 56 <= lat < 64 and 3 <= lon < 12:            # southwest Norway
        zone = 32
    elif 72 <= lat <= 84 and lon >= 0:              # Svalbard
        if lon < 9:
            zone = 31
        elif lon < 21:
            zone = 33
        elif lon < 33:
            zone = 35
        elif lon < 42:
            zone = 37
    return zone


def lat_band(lat):
    """MGRS/UTM latitude band letter (-80 to 84 only)."""
    return LAT_BANDS[min(int((lat + 80) // 8), len(LAT_BANDS) - 1)]


def utm_forward(lat, lon, zone):
    """WGS 84 lat/lon -> UTM easting, northing, convergence, point scale.

    Krueger series (sub-millimetre accuracy within a UTM zone). Returns
    (easting, northing, convergence_deg, scale).
    """
    n = WGS84_F / (2 - WGS84_F)
    big_a = WGS84_A / (1 + n) * (1 + n**2 / 4 + n**4 / 64)
    alpha = (
        n / 2 - 2 * n**2 / 3 + 5 * n**3 / 16 + 41 * n**4 / 180,
        13 * n**2 / 48 - 3 * n**3 / 5 + 557 * n**4 / 1440,
        61 * n**3 / 240 - 103 * n**4 / 140,
        49561 * n**4 / 161280,
    )

    lon0 = math.radians((zone - 1) * 6 - 180 + 3)
    phi = math.radians(lat)
    dlam = math.radians(lon) - lon0
    dlam = (dlam + math.pi) % (2 * math.pi) - math.pi

    e = math.sqrt(WGS84_E2)
    sinphi = math.sin(phi)
    # tan of the conformal latitude
    t = math.sinh(math.atanh(sinphi) - e * math.atanh(e * sinphi))
    xi_p = math.atan2(t, math.cos(dlam))
    eta_p = math.atanh(math.sin(dlam) / math.sqrt(1 + t * t))

    xi = xi_p
    eta = eta_p
    p = 1.0
    q = 0.0
    for j, a_j in enumerate(alpha, start=1):
        xi += a_j * math.sin(2 * j * xi_p) * math.cosh(2 * j * eta_p)
        eta += a_j * math.cos(2 * j * xi_p) * math.sinh(2 * j * eta_p)
        p += 2 * j * a_j * math.cos(2 * j * xi_p) * math.cosh(2 * j * eta_p)
        q += 2 * j * a_j * math.sin(2 * j * xi_p) * math.sinh(2 * j * eta_p)

    easting = UTM_FALSE_E + UTM_K0 * big_a * eta
    northing = UTM_K0 * big_a * xi
    if lat < 0:
        northing += UTM_FALSE_N_SOUTH

    gamma = math.atan(math.tan(xi_p) * math.tanh(eta_p)) + math.atan2(q, p)
    tau = math.tan(phi)
    scale = (UTM_K0 * big_a / WGS84_A * math.hypot(p, q)
             * math.sqrt((1 + tau * tau) / (t * t + math.cos(dlam) ** 2))
             * math.sqrt(1 - WGS84_E2 * sinphi ** 2))
    return easting, northing, math.degrees(gamma), scale


def mgrs_100km_square(zone, easting, northing):
    """MGRS 100 km grid-square letters (the last two letters of a Sentinel-2
    tile name such as 18MXV = zone 18, band M, square XV)."""
    col_letters = MGRS_COL_SETS[(zone - 1) % 3]
    col = col_letters[int(easting // 100000) - 1]
    row_offset = 5 if zone % 2 == 0 else 0
    row = MGRS_ROWS[(int(northing // 100000) + row_offset) % 20]
    return col + row


def epsg_for_utm(zone, north):
    return (32600 if north else 32700) + zone


def dms(value, pos, neg):
    hemi = pos if value >= 0 else neg
    value = abs(value)
    d = int(value)
    m = int((value - d) * 60)
    s = (value - d - m / 60) * 3600
    return f"{d}\u00b0{m:02d}'{s:06.3f}\"{hemi}"


def web_mercator(lat, lon):
    lat = max(min(lat, 85.0511287798066), -85.0511287798066)
    x = WGS84_A * math.radians(lon)
    y = WGS84_A * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
    return x, y


def crs_report(lat, lon):
    """Collect all CRS information for the point into a dict."""
    north = lat >= 0
    info = {"north": north}

    # --- Web Mercator (always defined) -------------------------------------
    info["web_mercator"] = web_mercator(lat, lon)

    # --- UTM or UPS --------------------------------------------------------
    if -80 <= lat <= 84:
        zone = utm_zone(lat, lon)
        band = lat_band(lat)
        epsg = epsg_for_utm(zone, north)
        e, n, gamma, k = utm_forward(lat, lon, zone)
        info.update(
            system="UTM", zone=zone, band=band, epsg=epsg,
            name=f"WGS 84 / UTM zone {zone}{'N' if north else 'S'}",
            central_meridian=(zone - 1) * 6 - 180 + 3,
            easting=e, northing=n, convergence=gamma, scale=k,
            false_northing=0.0 if north else UTM_FALSE_N_SOUTH,
            mgrs_square=mgrs_100km_square(zone, e, n),
            # distance in degrees of longitude to the nearest zone edge
            edge_distance=3 - abs(lon - ((zone - 1) * 6 - 180 + 3)),
        )
        # Neighbouring zone, for points close to a zone boundary
        if info["edge_distance"] < 0.25 and zone == int((lon + 180) // 6) % 60 + 1:
            cm = info["central_meridian"]
            neighbour = zone + (1 if lon > cm else -1)
            neighbour = (neighbour - 1) % 60 + 1
            info["neighbour_epsg"] = epsg_for_utm(neighbour, north)
            info["neighbour_zone"] = neighbour
        # Special zones
        if zone == 32 and 56 <= lat < 64 and 3 <= lon < 6:
            info["note"] = ("Norway exception: zone 32 is widened here "
                            "(3\u00b0E-12\u00b0E at 56\u00b0N-64\u00b0N).")
        elif 72 <= lat <= 84 and zone in (31, 33, 35, 37):
            info["note"] = "Svalbard exception: zones 32, 34 and 36 are not used."
    else:
        epsg = 32661 if north else 32761
        info.update(
            system="UPS", zone=None, band=None, epsg=epsg,
            name=f"WGS 84 / UPS {'North' if north else 'South'} (N,E)",
            note=("Beyond the UTM limits (80\u00b0S-84\u00b0N): the Universal "
                  "Polar Stereographic (UPS) system applies."),
        )

    # --- pyproj cross-check / official names -------------------------------
    if HAVE_PYPROJ:
        crs = CRS.from_epsg(info["epsg"])
        info["official_name"] = crs.name
        aou = crs.area_of_use
        if aou:
            info["area_of_use"] = (aou.name, aou.west, aou.south, aou.east, aou.north)
        tr = Transformer.from_crs(4326, info["epsg"], always_xy=True)
        px, py = tr.transform(lon, lat)
        info["pyproj_xy"] = (px, py)
    return info


def print_crs_report(lat, lon, info):
    line = "-" * 72
    print(f"\n{line}\nCOORDINATE REFERENCE SYSTEMS\n{line}")

    print("Geographic (input)")
    print("  CRS               : WGS 84 geographic, EPSG:4326 "
          "(datum EPSG:6326, ellipsoid EPSG:7030)")
    print(f"  Decimal degrees   : {lat:.6f}, {lon:.6f}")
    print(f"  Deg-min-sec       : {dms(lat, 'N', 'S')}  {dms(lon, 'E', 'W')}")

    print(f"\n{info['system']} (projected)")
    if info["system"] == "UTM":
        hemi = "North" if info["north"] else "South"
        print(f"  UTM zone          : {info['zone']}{info['band']}  "
              f"({info['zone']}{'N' if info['north'] else 'S'}, "
              f"{hemi}ern Hemisphere, latitude band {info['band']})")
        print(f"  EPSG code         : EPSG:{info['epsg']}")
        print(f"  CRS name          : {info['name']}")
        print(f"  Easting           : {info['easting']:,.2f} m E")
        print(f"  Northing          : {info['northing']:,.2f} m N")
        print(f"  Central meridian  : {info['central_meridian']}\u00b0")
        print(f"  Projection params : Transverse Mercator, scale factor "
              f"{UTM_K0} on the central meridian,")
        print(f"                      false easting {UTM_FALSE_E:,.0f} m, "
              f"false northing {info['false_northing']:,.0f} m")
        print(f"  Grid convergence  : {info['convergence']:+.4f}\u00b0")
        print(f"  Point scale factor: {info['scale']:.6f}")
        print(f"  MGRS 100 km square: {info['zone']}{info['band']}"
              f"{info['mgrs_square']}  (Sentinel-2 tile prefix)")
        if "neighbour_epsg" in info:
            print(f"  Near zone edge    : only {info['edge_distance']:.3f}\u00b0 of "
                  f"longitude from zone {info['neighbour_zone']} "
                  f"(EPSG:{info['neighbour_epsg']})")
    else:
        print(f"  EPSG code         : EPSG:{info['epsg']}")
        print(f"  CRS name          : {info['name']}")
    if "note" in info:
        print(f"  Note              : {info['note']}")

    if HAVE_PYPROJ:
        print("\npyproj cross-check")
        print(f"  Official name     : {info['official_name']}")
        if "area_of_use" in info:
            nm, w, s, e, n = info["area_of_use"]
            print(f"  Area of use       : {nm}")
            print(f"                      lon {w:g} to {e:g}, lat {s:g} to {n:g}")
        px, py = info["pyproj_xy"]
        if info["system"] == "UTM":
            print(f"  Difference        : dE = {(info['easting'] - px) * 1000:+.2f} mm, "
                  f"dN = {(info['northing'] - py) * 1000:+.2f} mm")
        else:
            print(f"  UPS (E, N)        : {px:,.2f}, {py:,.2f}")
    else:
        print("\n(Install pyproj for official CRS names/areas of use and UPS "
              "coordinates: pip install pyproj)")

    wx, wy = info["web_mercator"]
    print("\nWeb Mercator (used by Google Maps / OpenStreetMap tiles)")
    print("  CRS               : WGS 84 / Pseudo-Mercator, EPSG:3857")
    print(f"  X, Y              : {wx:,.2f}, {wy:,.2f} m")

    print("\nUse in code")
    print(f"  Geographic        : crs='EPSG:4326'")
    print(f"  Projected (metres): crs='EPSG:{info['epsg']}'")
    print(line)


# =============================================================================
# MAP LINKS
# =============================================================================

def build_urls(lat, lon):
    return {
        "Google Maps": f"https://www.google.com/maps/search/?api=1&query={lat},{lon}",
        "Google Street View": (
            "https://www.google.com/maps/@?api=1&map_action=pano"
            f"&viewpoint={lat},{lon}"
        ),
        "OpenStreetMap": (
            f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}"
            f"#map=17/{lat}/{lon}"
        ),
    }


def choose_and_open(urls, choice):
    names = list(urls)
    if choice is None:
        print("\nOpen which map?")
        for number, name in enumerate(names, 1):
            print(f"  {number}. {name}")
        print(f"  {len(names) + 1}. All of them")
        print("  0. None (just show the information)")
        choice = input("Choice [1]: ").strip() or "1"

    choice = str(choice).strip().lower()
    if choice in {"0", "n", "none"}:
        return
    if choice in {str(len(names) + 1), "a", "all"}:
        targets = names
    elif choice in {str(i) for i in range(1, len(names) + 1)}:
        targets = [names[int(choice) - 1]]
    else:
        sys.exit(f"Please choose 0-{len(names) + 1}.")
    for name in targets:
        webbrowser.open(urls[name])


# =============================================================================
# MAIN
# =============================================================================

def get_args():
    parser = argparse.ArgumentParser(
        description="Locate a point, report its UTM zone / EPSG / CRS "
                    "information and open it in a web map.")
    parser.add_argument("coords", nargs="*", metavar="LAT LON",
                        help="decimal degrees (south and west negative)")
    parser.add_argument("-p", "--place", help="place name to geocode / verify")
    parser.add_argument("-t", "--tolerance-km", type=float, default=None,
                        help=f"max mismatch between coordinates and place "
                             f"(default {TOLERANCE_KM:g} km)")
    parser.add_argument("-o", "--open", dest="open_choice", metavar="N",
                        help="map to open without asking: 1 Google Maps, "
                             "2 Street View, 3 OpenStreetMap, 4 all, 0 none")
    parser.add_argument("--outdir", default=None, metavar="DIR",
                        help=f"folder for the CRS-data .txt file "
                             f"(default {OUTPUT_DIR!r})")
    parser.add_argument("--no-save", action="store_true",
                        help="do not write the CRS-data .txt file")
    args = parser.parse_args()
    if len(args.coords) not in (0, 2):
        parser.error("give both LAT and LON, or neither")
    return args


def main():
    args = get_args()

    # Command-line values, if any, replace the USER INPUT block entirely
    if args.coords or args.place:
        lat, lon = (args.coords if args.coords else (None, None))
        place = args.place
    else:
        lat, lon, place = LAT, LON, PLACE
    tolerance = args.tolerance_km if args.tolerance_km is not None else TOLERANCE_KM

    try:
        loc = resolve_location(lat, lon, place, tolerance)
    except LocationError as error:
        sys.exit(f"Invalid location: {error}")

    lat, lon = loc["lat"], loc["lon"]
    urls = build_urls(lat, lon)

    # Everything printed in this block goes to the console AND to the buffer
    buffer = io.StringIO()
    with contextlib.redirect_stdout(Tee(sys.stdout, buffer)):
        print(f"\nLocation: {lat:.6f}, {lon:.6f}")
        print(f"Source  : {loc['source']}")
        if loc["place_name"]:
            print(f"Place   : {loc['place_name']}")
        if loc["distance_km"] is not None:
            print(f"Match   : coordinates are {loc['distance_km']:,.1f} km from "
                  "the place centre (inside tolerance or bounding box)")

        print_crs_report(lat, lon, crs_report(lat, lon))

        print("\nMap links")
        for name, url in urls.items():
            print(f"  {name}: {url}")

    if SAVE_TXT and not args.no_save:
        outdir = args.outdir if args.outdir is not None else OUTPUT_DIR
        try:
            path = save_report(buffer.getvalue(), lat, lon, outdir)
            print(f"\nReport saved to: {os.path.abspath(path)}")
        except OSError as error:
            print(f"\nWarning: could not save the report to {outdir!r} ({error})")
            try:
                path = save_report(buffer.getvalue(), lat, lon, ".")
                print(f"Saved to the current folder instead: {os.path.abspath(path)}")
            except OSError as error2:
                print(f"Warning: could not save the report at all ({error2})")

    choose_and_open(urls, args.open_choice)


if __name__ == "__main__":
    main()
