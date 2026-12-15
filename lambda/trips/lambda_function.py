import json
import uuid
from datetime import datetime, timedelta

import boto3
from botocore.exceptions import ClientError

db = boto3.resource("dynamodb")
rides = db.Table("Rides")
trips = db.Table("Trips")
TRIP_KEY = "tripID"  # must match the Trips partition key exactly
FMT = "%Y-%m-%dT%H:%M"


def reply(code, data):
    return {"statusCode": code, "body": json.dumps(data, default=list)}


def propose(user, body):
    ids = list(dict.fromkeys(body.get("rideIDs", [])))
    pickup = str(body.get("pickupPoint", "")).strip()
    if not 2 <= len(ids) <= 4 or not pickup:
        return reply(400, {"error": "Send 2 to 4 rideIDs and a pickupPoint"})

    found = [rides.get_item(Key={"rideID": i}).get("Item") for i in ids]
    if any(r is None or r["status"] != "OPEN" for r in found):
        return reply(409, {"error": "A ride is missing or already booked"})

    mine = next((r for r in found if r["userId"] == user), None)
    members = [r["userId"] for r in found]
    if mine is None or len(set(members)) != len(members):
        return reply(403, {"error": "Include your ride, and one ride per person"})

    times = [datetime.strptime(r["departureTime"], FMT) for r in found]
    if (len({r["matchKey"] for r in found}) != 1
            or max(times) - min(times) > timedelta(minutes=30)):
        return reply(409, {"error": "These rides do not match"})

    trip = {
        TRIP_KEY: str(uuid.uuid4()),
        "rideIDs": ids,
        "members": members,
        "confirmed": {user},
        "pickupPoint": pickup,
        "status": "PENDING",
        "createdAt": datetime.utcnow().strftime(FMT),
    }
    trips.put_item(Item=trip)
    return reply(200, trip)


def confirm(user, trip_id):
    key = {TRIP_KEY: trip_id}
    try:
        trip = trips.update_item(
            Key=key,
            UpdateExpression="ADD confirmed :u",
            ConditionExpression="contains(members, :id) AND #s = :p",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":u": {user}, ":id": user, ":p": "PENDING"},
            ReturnValues="ALL_NEW",
        )["Attributes"]
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        return reply(403, {"error": "Not your trip, or it is not pending"})

    if len(trip["confirmed"]) < len(trip["members"]):
        return reply(200, trip)

    # Everyone agreed: book all rides and the trip together, or nothing
    def change(table, item_key, old, new):
        return {"Update": {
            "TableName": table,
            "Key": item_key,
            "UpdateExpression": "SET #s = :new",
            "ConditionExpression": "#s = :old",
            "ExpressionAttributeNames": {"#s": "status"},
            "ExpressionAttributeValues": {":old": old, ":new": new},
        }}

    writes = [change("Rides", {"rideID": i}, "OPEN", "BOOKED")
              for i in trip["rideIDs"]]
    writes.append(change("Trips", key, "PENDING", "CONFIRMED"))
    try:
        db.meta.client.transact_write_items(TransactItems=writes)
    except ClientError as e:
        if e.response["Error"]["Code"] != "TransactionCanceledException":
            raise
        return reply(409, {"error": "A ride was booked elsewhere"})

    trip["status"] = "CONFIRMED"
    return reply(200, trip)


def lambda_handler(event, context):
    user = event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"]
    if event["routeKey"] == "POST /trips":
        return propose(user, json.loads(event.get("body") or "{}"))
    return confirm(user, event["pathParameters"]["tripID"])