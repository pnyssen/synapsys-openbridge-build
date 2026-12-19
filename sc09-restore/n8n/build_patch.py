"""Build the additive workflow patch from a prestate export and prove it changes nothing that exists.
usage: build_patch.py PRESTATE_EXPORT.json OUT_PATCHED.json OUT_REPORT.json"""
import copy, hashlib, json, os, sys, uuid
H = os.path.dirname(os.path.abspath(__file__))
pre = json.load(open(sys.argv[1]))
rd = lambda f: open(os.path.join(H, f)).read()
SP = "https://synapsysgroup.sharepoint.com/sites/SynapSys/_api/web/"
WM = "/sites/SynapSys/Shared%20Documents/SynapSys-Control/11_WORKING_MEMORY/"
CRED = {"microsoftSharePointOAuth2Api": {"id": "lt9ruoIiqiwvA2Hf", "name": "W18_SP_WorkingMemory_Audit_Read"}}  # existing read-only credential, reused
def nid(name): return str(uuid.uuid5(uuid.NAMESPACE_URL, "sc09-restore/" + name))  # deterministic ids
def http(name, url, pos, text=True, status=False):
    resp = {"response": {"fullResponse": False, "neverError": True, "responseFormat": "json" if not text else "text"}}
    if text: resp["response"]["outputPropertyName"] = "data"
    if status: resp = {"response": {"fullResponse": True, "neverError": True, "responseFormat": "text", "outputPropertyName": "data"}}
    return {"id": nid(name), "name": name, "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2, "position": pos, "onError": "continueRegularOutput",
            "credentials": CRED, "parameters": {"authentication": "predefinedCredentialType", "nodeCredentialType": "microsoftSharePointOAuth2Api", "method": "GET",
            "url": url, "sendBody": False, "sendHeaders": True, "specifyHeaders": "keypair", "headerParameters": {"parameters": [{"name": "Accept", "value": "application/json;odata=verbose"}]}, "options": resp}}
def code(name, js, pos, once=True):
    return {"id": nid(name), "name": name, "type": "n8n-nodes-base.code", "typeVersion": 2, "position": pos, "onError": "continueRegularOutput",
            "parameters": {"jsCode": js, "language": "javaScript", "mode": "runOnceForAllItems" if once else "runOnceForEachItem"}}
core = rd("classify_core.js")
new = [
 http("List Open INBOX Packets", "=" + json.dumps(SP + "GetFolderByServerRelativeUrl('" + WM + "MESH_QUEUE/INBOX')/Files?$select=Name,TimeLastModified&$orderby=TimeLastModified%20desc&$top=25"), [3100, -40], text=False),
 code("Select Recent INBOX Packets", rd("select_parse.js"), [3340, -40]),
 http("Read INBOX Packet", "={{ \"" + SP + "GetFileByServerRelativeUrl('" + WM + "MESH_QUEUE/INBOX/\"+$json.name+\"')/$value\" }}", [3580, -40], text=True),
 code("Parse INBOX Packet And Return Path", rd("parse_packet.js"), [3820, -40]),
 http("Check Expected Return Exact Path", "={{ \"" + SP + "GetFileByServerRelativeUrl('" + WM + "\"+$json.return_path+\"')?$select=Name,Length\" }}", [4060, -40], text=True, status=True),
 code("Classify INBOX Route State", core + "\n" + rd("node_wrapper.js"), [4300, -40]),
]
out = copy.deepcopy(pre); out["nodes"] += new
chain = [n["name"] for n in new]
c = out["connections"]; assert "Verify Live Navigator Cycle" not in c  # terminal in prestate
c["Verify Live Navigator Cycle"] = {"main": [[{"node": chain[0], "type": "main", "index": 0}]]}
for a, b in zip(chain, chain[1:]): c[a] = {"main": [[{"node": b, "type": "main", "index": 0}]]}
json.dump(out, open(sys.argv[2], "w"), indent=1, sort_keys=True)
# proof: originals untouched
H1 = lambda o: hashlib.sha256(json.dumps(o, sort_keys=True).encode()).hexdigest()
pre_nodes = {n["name"]: H1(n) for n in pre["nodes"]}; post_nodes = {n["name"]: H1(n) for n in out["nodes"]}
changed = [k for k in pre_nodes if pre_nodes[k] != post_nodes.get(k)]
conn_changed = [k for k in pre["connections"] if pre["connections"][k] != out["connections"].get(k)]
rep = {"prestate_nodes": len(pre_nodes), "poststate_nodes": len(post_nodes), "added_nodes": chain, "existing_nodes_changed": changed,
       "existing_connections_changed": conn_changed, "added_connections": sorted(set(out["connections"]) - set(pre["connections"])),
       "no_new_credentials": all(n.get("credentials") == CRED for n in new if n.get("credentials")), "write_methods_in_new_nodes": [n["name"] for n in new if n["parameters"].get("method") not in (None, "GET")]}
assert not changed and not conn_changed and not rep["write_methods_in_new_nodes"]
json.dump(rep, open(sys.argv[3], "w"), indent=1); print(json.dumps(rep, indent=1))
