import json, boto3
from botocore.exceptions import ClientError
from datetime import datetime, timezone

db = boto3.resource("dynamodb")
reports = db.Table("Reports")
trips = db.Table("Trips")
REASONS = {"UNSAFE_DRIVING", "HARASSMENT", "NO_SHOW", "FAKE_PROFILE", "OTHER"}


def resp(code, obj):
    return {"statusCode": code, "body": json.dumps(obj)}


def lambda_handler(event, context):
    reporter = event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"]
    try:
        body = json.loads(event.get("body") or "{}")
    except ValueError:
        return resp(400, {"error": "Invalid JSON"})

    trip_id, reported, reason = body.get("tripID"), body.get("reportedUserId"), body.get("reason")
    if not trip_id or not reported or reason not in REASONS:
        return resp(400, {"error": "tripID, reportedUserId and a valid reason are required",
                          "reasons": sorted(REASONS)})
    if reported == reporter:
        return resp(400, {"error": "You cannot report yourself"})

    trip = trips.get_item(Key={"tripID": trip_id}).get("Item")
    if (not trip or trip["status"] != "CONFIRMED"
            or reporter not in trip["members"] or reported not in trip["members"]):
        return resp(403, {"error": "Both users must be members of the same confirmed trip"})

    item = {
        "reportId": f"{trip_id}#{reporter}#{reported}",   # one report per pair per trip
        "tripID": trip_id,
        "reporterId": reporter,
        "reportedUserId": reported,
        "reason": reason,
        "details": str(body.get("details", ""))[:500],
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "status": "NEW",
    }
    try:
        reports.put_item(Item=item, ConditionExpression="attribute_not_exists(reportId)")
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return resp(409, {"error": "You already reported this person for this trip"})
        raise
    return resp(201, {"status": "NEW"})