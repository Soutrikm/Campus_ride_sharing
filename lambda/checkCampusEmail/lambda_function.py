ALLOWED_DOMAIN = "kiit.ac.in"

def lambda_handler(event, context):
    email = event["request"]["userAttributes"].get("email", "").lower()
    if email.split("@")[-1] != ALLOWED_DOMAIN:
        raise Exception("Please sign up with your campus email.")
    return event