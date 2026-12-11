"""Build inactive credential-free candidates from the exact exported node definitions."""

import json
from itertools import pairwise
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text())


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Patch anchor count is {source.count(old)}: {old[:60]}")
    return source.replace(old, new)


def chain(workflow, names):
    workflow["connections"] = {
        a: {"main": [[{"node": b, "type": "main", "index": 0}]]}
        for a, b in pairwise(names)
    }
    for index, name in enumerate(names):
        node = next(n for n in workflow["nodes"] if n["name"] == name)
        node.setdefault("id", str(uuid5(NAMESPACE_URL, workflow["id"] + "/" + name)))
        node["position"] = [index * 240, 0]


def build(kind):
    canary = kind == "canary"
    version = "canary-v7" if canary else "resolver-v28"
    workflow = read(HERE / (version + ".json"))
    desc = "invocation_canary" if canary else "resolver"
    patch = read(HERE.parent / (desc + "_patch_candidate.json"))
    assert patch["_patch_candidate"]["based_on_versionId"] == workflow["versionId"]
    params = {n["name"]: n["parameters"] for n in workflow["nodes"]}
    if canary:
        change = patch["verify_replacement"]
        verify = params["Verify Invocation"]
        verify["jsCode"] = replace_once(verify["jsCode"], change["old"], change["new"])
        for node in patch["new_nodes"]:
            if node["name"] == "Resolve Signed Entitlement":
                node["parameters"]["jsCode"] = """const v=$input.first().json;
if(v.ok!==true || v.verified!==true || !v.identity) throw Error('VERIFICATION_OR_ENTITLEMENT_REFUSED');
return [{json:{verified:true,entitled:true,invocation_id:v.identity.invocation_id}}];"""
            if node["name"] == "Confirm Claim Readback":
                params_confirm = node["parameters"]
                params_confirm["jsCode"] = replace_once(
                    params_confirm["jsCode"],
                    "json:{admitted:true,invocation_id:expected.invocation_id}",
                    "json:{...$('Verify Invocation').first().json,admitted:true,invocation_id:expected.invocation_id}",
                )
            if node["type"] == "n8n-nodes-base.httpRequest":
                params_http = node["parameters"]
                params_http["authentication"] = "predefinedCredentialType"
                params_http["nodeCredentialType"] = params_http.pop("genericAuthType")
            node.pop("credentials", None)
            workflow["nodes"].append(node)
        # lastNode propagates an upstream Code-node refusal as HTTP 500.
        # responseNode can instead return an empty HTTP 200 if the node is never reached.
        params["Canary Webhook"]["responseMode"] = "lastNode"
        workflow["nodes"] = [n for n in workflow["nodes"] if n["name"] != "Respond"]
        chain(workflow, patch["serial_order"][:-1])
    else:
        work = patch["new_node"]
        work.pop("_note", None)
        workflow["nodes"].append(work)
        params["Read Service Contract"].update(
            patch["modified_node_read_service_contract"]["parameters"]
        )
        route = params["Read Live Route Capability Registry"]
        route["jsonBody"] = replace_once(
            route["jsonBody"],
            "'x_active'],limit:50",
            "'x_active','x_context_id','x_target_system'],limit:50",
        )
        profile = params["Resolve Execution Profile"]
        edits = patch["modified_node_resolve_execution_profile"]["parameters"]
        for edit in [
            edits["insertions"][0],
            edits["insertion_inside_liveProviders_map_before_return"],
        ]:
            profile["jsCode"] = replace_once(
                profile["jsCode"],
                edit["after_line"],
                edit["after_line"] + "\n" + edit["add"],
            )
        edit = edits["replacement_inside_liveProviders_map"]
        profile["jsCode"] = replace_once(profile["jsCode"], edit["old"], edit["new"])
        chain(
            workflow,
            [
                "Service Resolve Webhook",
                work["name"],
                "Read Service Contract",
                "Read Live Route Capability Registry",
                "Resolve Execution Profile",
            ],
        )
    return workflow


if __name__ == "__main__":
    for kind in ("canary", "resolver"):
        (HERE / (kind + "-candidate.json")).write_text(
            json.dumps(build(kind), indent=2) + "\n"
        )
