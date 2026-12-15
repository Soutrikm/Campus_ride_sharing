import json, os, uuid, boto3
from decimal import Decimal
from datetime import datetime, timedelta
from boto3.dynamodb.conditions import Key

table = boto3.resource("dynamodb").Table("Rides")
routes = boto3.client("geo-routes", region_name=os.environ.get("AWS_REGION", "ap-southeast-2"))
FMT = "%Y-%m-%dT%H:%M"


def pickup_gap(a, b):
    """Walking distance (m) and time (s) between two pickup points."""
    try:
        res = routes.calculate_routes(
            Origin=[float(a["lng"]), float(a["lat"])],        # [longitude, latitude]
            Destination=[float(b["lng"]), float(b["lat"])],
            TravelMode="Pedestrian",
        )
        route = res["Routes"][0]
        dist = dur = 0
        found = False
        for leg in route.get("Legs", []):
            details = leg.get("PedestrianLegDetails") or leg.get("VehicleLegDetails") or {}
            o = details.get("Summary", {}).get("Overview", {})
            if "Distance" in o and "Duration" in o:
                dist += o["Distance"]
                dur += o["Duration"]
                found = True
        if not found:
            print("ROUTE SHAPE:", json.dumps(route, default=str)[:1500])
            return {}
        return {"pickupDistanceM": dist, "pickupDurationS": dur}
    except Exception as e:
        print("Location Service error:", e)   # never break posting a ride
        return {}

def lambda_handler(event, context):
    # parse_float=Decimal because DynamoDB rejects Python floats
    body = json.loads(event["body"], parse_float=Decimal)
    time = datetime.strptime(body["departureTime"], FMT)
    ride = {
        "rideID": str(uuid.uuid4()),
        "userId": event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"],
        "matchKey": f'{body["destination"].upper()}#{time.date()}',
        "departureTime": time.strftime(FMT),
        "status": "OPEN",
    }
    if body.get("pickup"):                       # {"lng": 85.81, "lat": 20.35}
        ride["pickup"] = body["pickup"]

    window = timedelta(minutes=30)
    found = table.query(
        IndexName="matchIndex",
        KeyConditionExpression=Key("matchKey").eq(ride["matchKey"])
        & Key("departureTime").between(
            (time - window).strftime(FMT), (time + window).strftime(FMT)),
    )["Items"]
    table.put_item(Item=ride)

    matches = [r for r in found
               if r["status"] == "OPEN" and r["userId"] != ride["userId"]]
        
    # Add pickup distance/time to each match, then sort nearest first
    if ride.get("pickup"):
        for m in matches[:10]:                   # cap calls per request
            if m.get("pickup"):
                m.update(pickup_gap(ride["pickup"], m["pickup"]))
        matches.sort(key=lambda m: m["pickupDurationS"] if m.get("pickupDurationS") is not None else float("inf"))

    return {"statusCode": 200,
            "body": json.dumps({"ride": ride, "matches": matches},
                               default=lambda o: float(o) if isinstance(o, Decimal) else str(o))}
