# Campus Ride Share

A campus-only ride-sharing app for hostel students and staff travelling to the station or airport.

## Problem

At term breaks, hostel students and staff book separate cabs along the same route, so everyone pays more than they need to.

## Solution

1. Sign in with a verified campus account.
2. Post your travel time and destination.
3. Get matched with others leaving in the same departure window.
4. Confirm a shared pickup point as a group.
5. Travel. Every trip is saved as a record, with an option to report safety issues.

Payments are handled outside the app.

## Architecture

```mermaid
flowchart LR
    U[User] --> C[Amazon Cognito]
    U --> G[API Gateway]
    C -. token check .-> G
    G --> L[Lambda: matching logic]
    L --> D[(DynamoDB: rides and trips)]
    L --> S[Amazon Location Service]
```

| Service | Role |
|---|---|
| Amazon Cognito | Login with campus accounts |
| API Gateway + Lambda | API and ride matching |
| DynamoDB | Ride requests and trip records |
| Amazon Location Service | Route and pickup point |

## Safety and privacy

- Only verified campus accounts can sign in.
- Each trip is recorded, and members can report a problem.
- No payment details are collected.

## Configuration

No `.env` file or secrets are stored in this repository. Set configuration values as Lambda environment variables, and keep any secrets in AWS Secrets Manager or SSM Parameter Store.

## Status

Hackathon project, in development.
