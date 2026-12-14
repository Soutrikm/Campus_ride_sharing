import json, uuid, boto3
from datetime import datetime, timedelta
from boto3.dynamodb.conditions import Key

table = boto3.resource("dynamodb").Table("Rides")
FMT = "%Y-%m-%dT%H:%M"

def lambda_handler(event, context):
    body = json.loads(event["body"])
    time = datetime.strptime(body["departureTime"], FMT)
    ride = {
        "rideID": str(uuid.uuid4()),
        "userId": event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"],
        "matchKey": f'{body["destination"].upper()}#{time.date()}',
        "departureTime": time.strftime(FMT),
        "status": "OPEN",
    }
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
    return {"statusCode": 200,
            "body": json.dumps({"ride": ride, "matches": matches})}
