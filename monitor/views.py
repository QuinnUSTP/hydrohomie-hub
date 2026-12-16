from datetime import timedelta
from .roles import RoleAllowed
from django.utils import timezone
from rest_framework import generics
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Alert, AlertThreshold, SensorNode, SensorReading
from .serializers import (
    AlertSerializer,
    SensorNodeSerializer,
    SensorReadingSerializer,
)
from .services import save_reading

# A node counts as offline if it has not been heard from for this long.
OFFLINE_AFTER = timedelta(seconds=120)
RECENT_READINGS = 10


def level_scale(node, latest, threshold):
    """Water level for the dashboard fill.

    0% is the river bed and 100% is the sensor, using the node's sensor height.
    Returns (level_cm, level_pct, alert_pct); each is None when it cannot be known.
    """
    height = node.sensor_height_cm
    if not height or height <= 0:
        return None, None, None
    alert_pct = None
    if threshold is not None and threshold.alert_distance_cm is not None:
        alert_pct = round(min(100.0, max(0.0, (height - threshold.alert_distance_cm) / height * 100)), 1)
    if latest is None or latest.distance_cm is None:
        return None, None, alert_pct
    level_cm = round(max(0.0, height - latest.distance_cm), 1)
    level_pct = round(min(100.0, level_cm / height * 100), 1)
    return level_cm, level_pct, alert_pct


class NodeListView(generics.ListAPIView):
    permission_classes = [RoleAllowed]
    queryset = SensorNode.objects.all()
    serializer_class = SensorNodeSerializer


class ReadingListCreateView(generics.ListCreateAPIView):
    permission_classes = [RoleAllowed]
    serializer_class = SensorReadingSerializer

    def get_queryset(self):
        queryset = SensorReading.objects.select_related("node")
        node_id = self.request.query_params.get("node")
        if node_id:
            queryset = queryset.filter(node__node_id=node_id)
        return queryset

    def perform_create(self, serializer):
        data = serializer.validated_data
        serializer.instance = save_reading(
            node=data["node"],
            distance_cm=data.get("distance_cm"),
            float_triggered=data.get("float_triggered", False),
        )


class AlertListView(generics.ListAPIView):
    permission_classes = [RoleAllowed]
    serializer_class = AlertSerializer

    def get_queryset(self):
        queryset = Alert.objects.select_related("node")
        status = self.request.query_params.get("status", "").upper()
        if status in (Alert.Status.ACTIVE, Alert.Status.RESOLVED):
            queryset = queryset.filter(status=status)
        return queryset


class StatusView(APIView):
    permission_classes = [RoleAllowed]
    """One request that gives the dashboard everything it needs to redraw."""

    def get(self, request):
        now = timezone.now()
        active_alerts = {
            alert.node_id: alert
            for alert in Alert.objects.filter(status=Alert.Status.ACTIVE)
        }
        thresholds = {
            t.node_id: t for t in AlertThreshold.objects.filter(is_active=True)
        }

        nodes = []
        for node in SensorNode.objects.filter(is_active=True):
            recent = list(node.readings.all()[:RECENT_READINGS])
            latest = recent[0] if recent else None
            online = node.last_seen is not None and now - node.last_seen <= OFFLINE_AFTER
            alert = active_alerts.get(node.id)
            threshold = thresholds.get(node.id)

            ultrasonic_high = (
                latest is not None
                and latest.distance_cm is not None
                and threshold is not None
                and latest.distance_cm <= threshold.alert_distance_cm
            )
            float_high = latest is not None and latest.float_triggered

            level_cm, level_pct, alert_pct = level_scale(node, latest, threshold)

            if alert is not None:
                state = "alert"
            elif not online:
                state = "offline"
            elif ultrasonic_high or float_high:
                state = "check"
            else:
                state = "normal"

            nodes.append(
                {
                    "node_id": node.node_id,
                    "name": node.name,
                    "location": node.location,
                    "state": state,
                    "online": online,
                    "last_seen": node.last_seen,
                    "distance_cm": latest.distance_cm if latest else None,
                    "float_triggered": latest.float_triggered if latest else None,
                    "alert_distance_cm": threshold.alert_distance_cm if threshold else None,
                    "sensor_height_cm": node.sensor_height_cm,
                    "level_cm": level_cm,
                    "level_pct": level_pct,
                    "alert_pct": alert_pct,
                    "alert_since": alert.created_at if alert else None,
                    "recent": [
                        {
                            "time": r.created_at,
                            "distance_cm": r.distance_cm,
                            "float_triggered": r.float_triggered,
                        }
                        for r in recent
                    ],
                }
            )

        return Response({"server_time": now, "nodes": nodes})