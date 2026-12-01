"""Coordinate provenance, bounded geocoding and district corrections."""
import math


def distance(a, b):
    lat1, lat2 = map(math.radians, (a[0], b[0]))
    delta_lat, delta_lon = math.radians(b[0]-a[0]), math.radians(b[1]-a[1])
    h = math.sin(delta_lat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(delta_lon/2)**2
    return 6371 * 2 * math.asin(min(1, math.sqrt(h)))


def valid(point, bounds):
    if point is None or None in point:
        return False
    lat, lon = point
    return math.isfinite(lat) and math.isfinite(lon) and (lat, lon) != (0, 0) and bounds[0] <= lat <= bounds[1] and bounds[2] <= lon <= bounds[3]


def resolve(row, bounds, wikidata, geocode, centers):
    listed = row['lat'] is not None and row['lon'] is not None
    point = (row['lat'], row['lon']) if listed else None
    source = 'wikivoyage' if listed else None
    quality = 'listed' if listed else 'none'
    if point and not valid(point, bounds):
        row['flags'].append('out_of_area')
        point = None
    if point is None and row['wikidata_id']:
        point = wikidata.get(row['wikidata_id'])
        source, quality = 'wikidata', 'wikidata'
        if point is not None and not valid(point, bounds):
            row['flags'].append('out_of_area')
            point = None
    # Never geocode a listing with a Wikidata ID or any listed coordinate.
    if point is None and row['wikidata_id'] is None and row['lat'] is None and row['lon'] is None:
        query = ', '.join(v for v in (row['name'], row['address'], row['city']) if v)
        for candidate in geocode(query):
            try:
                candidate_point = (float(candidate['lat']), float(candidate['lon']))
            except (KeyError, TypeError, ValueError):
                continue
            if valid(candidate_point, bounds):
                point, source, quality = candidate_point, 'nominatim', 'geocoded'
                break
            row['flags'].append('out_of_area')
    if point is None:
        row.update(lat=None, lon=None, coord_source=None, coord_quality='none')
    else:
        row.update(lat=point[0], lon=point[1], coord_source=source, coord_quality=quality)
        center = row['district_center']
        if center and distance(point, center) > 1.5 and centers:
            nearest = min(centers, key=lambda name: distance(point, centers[name]))
            if nearest != row['neighborhood_listed'] and distance(point, centers[nearest]) < distance(point, center):
                row['neighborhood_effective'] = nearest
                row['flags'].append('neighborhood_corrected')
    row['flags'] = sorted(set(row['flags']))
    return row
