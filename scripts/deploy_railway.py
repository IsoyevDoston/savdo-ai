#!/usr/bin/env python3
"""Targeted deploy: serviceInstanceDeploy(latestCommit) + poll to terminal."""
import json, sys, time, urllib.request
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

HOST = "backboard.railway.app"
URL = f"https://{HOST}/graphql/v2"
SERVICE_ID = "5d2f8649-93af-42a5-8d56-ece16129dd0b"
PROJECT_ID = "69c4f6b8-77bb-4bd6-8649-61c32479c965"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused")

def gql(query, variables=None):
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(URL, data=body, headers={
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
        "Accept": "application/json",
    }, method="POST")
    add_surrogate_to_request(req, "custom.railway", allowed_hosts=[HOST])
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=60) as resp:
        out = read_json_response(resp)
    if out.get("errors"):
        raise RuntimeError(json.dumps(out["errors"])[:800])
    return out["data"]

envs = gql("query($id: String!) { project(id: $id) { environments { edges { node { id name } } } } }",
           {"id": PROJECT_ID})["project"]["environments"]["edges"]
env = next(e["node"] for e in envs if e["node"]["name"] == "production")
print("env:", env["name"], env["id"])
ok = gql("mutation($sid: String!, $eid: String!) { serviceInstanceDeploy(serviceId: $sid, environmentId: $eid, latestCommit: true) }",
         {"sid": SERVICE_ID, "eid": env["id"]})["serviceInstanceDeploy"]
print("deploy triggered:", ok)
for i in range(60):
    d = gql("query($sid: String!) { deployments(input: {serviceId: $sid}, first: 1) { edges { node { id status createdAt } } } }",
            {"sid": SERVICE_ID})["deployments"]["edges"][0]["node"]
    print(i, d["id"][:8], d["status"], d["createdAt"], flush=True)
    if d["status"] in ("SUCCESS", "FAILED", "CRASHED", "REMOVED"):
        print("FINAL:", d["status"], d["id"])
        sys.exit(0 if d["status"] == "SUCCESS" else 1)
    time.sleep(10)
print("TIMEOUT")
sys.exit(2)
