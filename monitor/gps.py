"""Node positions reported by GPS over LoRa."""
import math

# About 5 m. Smaller changes are GPS jitter and must not move the public map.
MIN_MOVE_DEGREES = 0.00005


def parse_position(data):
    """Check a hub JSON dict such as {"node": "node1", "lat": 8.48, "lng": 124.65}.

    Returns (node_id, lat, lng), or None if it is not a usable position.
    """
    if not isinstance(data, dict):
        return None
    node = data.get("node")
    lat = data.get("lat")
    lng = data.get("lng")
    if not isinstance(node, str) or not node:
        return None
    for value in (lat, lng):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        if not math.isfinite(value):
            return None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    if lat == 0 and lng == 0:
        return None  # a GPS without a fix reports zeros
    return node, float(lat), float(lng)


def apply_position(node, lat, lng):
    """Save a GPS position on a node.

    Fills an empty position. Replaces an existing one only when the node has
    "use GPS" ticked and it moved more than a few metres.
    Returns "filled", "updated" or None (nothing changed).
    """
    empty = node.latitude is None or node.longitude is None
    if not empty:
        if not node.use_gps:
            return None
        moved = (
            abs(node.latitude - lat) >= MIN_MOVE_DEGREES
            or abs(node.longitude - lng) >= MIN_MOVE_DEGREES
        )
        if not moved:
            return None
    node.latitude = round(lat, 6)
    node.longitude = round(lng, 6)
    node.save(update_fields=["latitude", "longitude"])
    return "filled" if empty else "updated"
