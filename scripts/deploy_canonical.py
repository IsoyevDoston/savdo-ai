#!/usr/bin/env python3
"""Deploy canonical Savdo service via serviceInstanceDeploy(latestCommit:true)."""
import json, sys, time, urllib.request, urllib.error
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

HOST = "backboard.railway.app"
URL = f"https://{HOST}/graphql/v2"
SVC = "5d2f8649-93af-42a5-8d56-ece16129dd0b"
ENV = "cbe70e48-bb4f-48bd-93a1-70c6abc2bf03"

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
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=60) as resp:
            out = read_json_response(resp)
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, e.read()[:800]); raise
    if out.get("errors"):
        raise RuntimeError(json.dumps(out["errors"])[:800])
    return out["data"]

me = gql("query { me { id name } }")
print("account ok:", me["me"]["name"])
dep = gql("mutation($sid:String!,$eid:String!){ serviceInstanceDeploy(serviceId:$sid, environmentId:$eid, latestCommit:true) }",
          {"sid": SVC, "eid": ENV})
dep_id = dep["serviceInstanceDeploy"]
print("deployment:", dep_id)
PID = "69c4f6b8-77bb-4bd6-8649-61c32479c965"
for i in range(60):
    time.sleep(10)
    dep = gql("""query($input: DeploymentListInput!) {
        deployments(first: 3, input: $input) { edges { node { id status } } } }""",
        {"input": {"projectId": PID, "serviceId": SVC, "environmentId": ENV}})
    nodes = [e["node"] for e in dep["deployments"]["edges"]]
    match = next((n for n in nodes if n["id"] == dep_id), nodes[0] if nodes else {"status": "NONE"})
    st = match["status"]
    print(f"poll {i}: {st}", flush=True)
    if st in ("SUCCESS", "FAILED", "CRASHED", "REMOVED"):
        print("FINAL", dep_id, st); break
