#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Thu Dec 17 10:33:44 2026

@author: bruce-vdb, claude

Open a latitude/longitude in Google Maps, Street View or OpenStreetMap.
"""


import sys
import webbrowser


# =============================================================================
# USER INPUT (decimal degrees; South and West are negative)
# =============================================================================

# Tiputini Biodiversity Station} \newline (Ecuador) & $-0.638050$ & $-76.149810$ & 
# Exact field station anchor on the north bank of the Tiputini River (eastern edge of Yasun\'i).

LAT = -0.638050
LON = -76.149810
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


def parse_coords(lat_text, lon_text):
    lat = float(lat_text.strip().rstrip(","))
    lon = float(lon_text.strip())
    if not -90 <= lat <= 90:
        raise ValueError("Latitude must be between -90 and 90.")
    if not -180 <= lon <= 180:
        raise ValueError("Longitude must be between -180 and 180.")
    return lat, lon


def main():
    try:
        # Command-line values, if given, override LAT and LON above
        if len(sys.argv) == 3:
            lat, lon = parse_coords(sys.argv[1], sys.argv[2])
        else:
            lat, lon = parse_coords(str(LAT), str(LON))
    except ValueError as error:
        sys.exit(f"Invalid coordinates: {error}")

    print(f"Location: {lat}, {lon}\n")
    urls = build_urls(lat, lon)
    for name, url in urls.items():
        print(f"{name}: {url}")

    names = list(urls)
    print("\nOpen which one?")
    for number, name in enumerate(names, 1):
        print(f"  {number}. {name}")
    choice = input("Choice [1]: ").strip() or "1"

    if choice not in {"1", "2", "3"}:
        sys.exit("Please choose 1, 2 or 3.")
    webbrowser.open(urls[names[int(choice) - 1]])


if __name__ == "__main__":
    main()
