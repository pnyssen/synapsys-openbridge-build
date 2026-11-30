"""Read-only evidence adapter for the existing SynapSys acceptance register.
No network access, writes to operational systems, authority or PPV changes.
Run: python checks.py evidence.json > results.json
"""
import json, sys
from dataclasses import dataclass
from typing import Callable

@dataclass(frozen=True)
class Check:
    id: str
    service: str
    method: str
    scope: str
    improvement: str
    fields: tuple
    predicate: Callable
    positive: dict
    negative: dict


def row(i, service, method, scope, improvement, fields, pred, positive, negative):
    return Check(f'L{i:02d}', service, method, scope, improvement, tuple(fields.split()), pred, positive, negative)

checks = [
row(1,'SC-05','D002-XOT','Runtime identity','Bind each receipt to exact backend, database and expected actor.','backend database actor expected_actor identity_matches',lambda d: bool(d['backend']) and bool(d['database']) and d['actor']==d['expected_actor'] and d['identity_matches'] is True,dict(backend='test',database='fixture',actor='a',expected_actor='a',identity_matches=True),dict(backend='test',database='fixture',actor='b',expected_actor='a',identity_matches=False)),
row(2,'GV-NAV-002','D002-SFA','Six peer menu order','Assert ordered six-peer navigation, not menu presence.','top_menus',lambda d:d['top_menus']==['Navigator','Strategies','Form','Flow','Evolve','Architecture'],dict(top_menus=['Navigator','Strategies','Form','Flow','Evolve','Architecture']),dict(top_menus=['Navigator','Strategies','Architecture','Form','Flow','Evolve'])),
row(3,'SB-02','D002-OHS','Architecture sections','Assert eight architecture sections in the intended order.','architecture_sections',lambda d:d['architecture_sections']==['Form','Flow','Evolve','Value','Kinematics','Fractals','Mesh','Lenses'],dict(architecture_sections=['Form','Flow','Evolve','Value','Kinematics','Fractals','Mesh','Lenses']),dict(architecture_sections=['Form','Flow','Evolve','Mesh','Lenses'])),
row(4,'SC-10','D002-RULE','Prior menu/action identity preservation','Compare original IDs and model-qualified action targets against the current tree.','baseline_menus retained_menu_actions',lambda d:d['baseline_menus']>0 and d['retained_menu_actions']==d['baseline_menus'],dict(baseline_menus=61,retained_menu_actions=61),dict(baseline_menus=61,retained_menu_actions=60)),
row(5,'GV-NAV-002','D002-SFA','Action resolution','Resolve every distinct action using its model and native ID.','requested_action_count resolved_action_count',lambda d:d['requested_action_count']>0 and d['resolved_action_count']==d['requested_action_count'],dict(requested_action_count=61,resolved_action_count=61),dict(requested_action_count=61,resolved_action_count=60)),
row(6,'GV-NAV-002','D002-SFA','Terminal menu integrity','Detect leaf menus with neither action nor children.','menu_count orphan_leaf_count',lambda d:d['menu_count']>0 and d['orphan_leaf_count']==0,dict(menu_count=101,orphan_leaf_count=0),dict(menu_count=101,orphan_leaf_count=1)),
row(7,'GV-NAV-002','D002-SFA','FFE operating overview and doorway metadata','Check the three overview actions and five representative operating doorways independently of render acceptance.','overview_client_actions matched_operating_doors',lambda d:d['overview_client_actions']==3 and d['matched_operating_doors']==5,dict(overview_client_actions=3,matched_operating_doors=5),dict(overview_client_actions=2,matched_operating_doors=4)),
row(8,'SB-02','D002-OHS','Kinematic action placement and verb population','Distinguish nine action views and 27 verb records from semantic and K-kind conformance.','kinematic_action_views verb_records',lambda d:d['kinematic_action_views']==9 and d['verb_records']==27,dict(kinematic_action_views=9,verb_records=27),dict(kinematic_action_views=9,verb_records=26)),
row(9,'SC-05','D002-XOT','Role and browser acceptance','Require named entitled actor journeys, negative foreign access and all required viewport checks.','actor_journey_pass foreign_access_denied viewport_pass',lambda d:all(d[k] is True for k in ['actor_journey_pass','foreign_access_denied','viewport_pass']),dict(actor_journey_pass=True,foreign_access_denied=True,viewport_pass=True),dict(actor_journey_pass=True,foreign_access_denied=False,viewport_pass=True)),
row(10,'SC-10','D002-RULE','Native Service identity census','Check distinct Service codes against the observed census; preserve lifecycle exclusions.','service_count unique_codes expected_census',lambda d:d['service_count']>0 and d['service_count']==d['unique_codes']==d['expected_census'],dict(service_count=49,unique_codes=49,expected_census=49),dict(service_count=49,unique_codes=48,expected_census=49)),
row(11,'GV-GOV-004','D002-CGE','Active Service contract field coverage','Check input, outcome, acceptance, authority and learning fields per active Service.','active_services complete_contracts',lambda d:d['active_services']>0 and d['complete_contracts']==d['active_services'],dict(active_services=29,complete_contracts=29),dict(active_services=29,complete_contracts=28)),
row(12,'SC-10','D002-RULE','Source lineage field coverage','Require source hash fields for all Service rows; raw-byte rehash remains a separate evidence gate.','service_count source_hash_present',lambda d:d['service_count']>0 and d['source_hash_present']==d['service_count'],dict(service_count=49,source_hash_present=49),dict(service_count=49,source_hash_present=48)),
row(13,'SC-04','D002-WRB','Existing native Method lineage and lifecycle','Match native Method ID to V19 lineage and active Method lifecycle.','bound_active_services matched_active_method_lineage',lambda d:d['bound_active_services']>0 and d['matched_active_method_lineage']==d['bound_active_services'],dict(bound_active_services=25,matched_active_method_lineage=25),dict(bound_active_services=25,matched_active_method_lineage=24)),
row(14,'SC-04','D002-WRB','Required active Service Method coverage','Require an effective Method or a governed exception per active Service; reject silent gaps.','active_services bound_active_services approved_method_exceptions',lambda d:d['active_services']>0 and d['bound_active_services']+d['approved_method_exceptions']==d['active_services'],dict(active_services=29,bound_active_services=25,approved_method_exceptions=4),dict(active_services=29,bound_active_services=25,approved_method_exceptions=0)),
row(15,'SB-02','D002-OHS','Priority SC-04 and SB-02 native Method binding','Pin the first reuse specimen and architecture specimen to their correct Methods.','sc04_method sb02_method priority_lineage_match',lambda d:d['sc04_method']=='D002-WRB' and d['sb02_method']=='D002-OHS' and d['priority_lineage_match'] is True,dict(sc04_method='D002-WRB',sb02_method='D002-OHS',priority_lineage_match=True),dict(sc04_method='D002-OHS',sb02_method='D002-OHS',priority_lineage_match=False)),
row(16,'SC-04','D002-WRB','First Service-Method-Pattern chain','Test the priority SC-04 native Pattern edge; loaded Pattern rows alone cannot pass.','priority_pattern_link_count',lambda d:d['priority_pattern_link_count']>=1,dict(priority_pattern_link_count=1),dict(priority_pattern_link_count=0)),
row(17,'GV-GOV-004','D002-CGE','Effective catalogue readiness','Check active readiness and common standard binding; do not equate contract text with invokability.','active_services active_ready active_standard_bound',lambda d:d['active_services']>0 and d['active_ready']==d['active_services']==d['active_standard_bound'],dict(active_services=29,active_ready=29,active_standard_bound=29),dict(active_services=29,active_ready=0,active_standard_bound=15)),
row(18,'SM-01','D002-RULE','Real Work Object and value acceptance','Require entitled native Service/Method traversal, observed Outcome and human acceptance of net Benefit, plus qualified Asset evidence for any Asset claim.','journey_observed outcome_accepted benefit_accepted asset_claim_valid',lambda d:all(d[k] is True for k in ['journey_observed','outcome_accepted','benefit_accepted','asset_claim_valid']),dict(journey_observed=True,outcome_accepted=True,benefit_accepted=True,asset_claim_valid=True),dict(journey_observed=True,outcome_accepted=True,benefit_accepted=False,asset_claim_valid=False)),
row(19,'GV-TEC-001','D002-WRB','Released worker retention correction','Test both exact retention settings and active worker; separate rollback and unrelated settings.','worker_active save_success save_error',lambda d:d['worker_active'] is True and d['save_success']==d['save_error']=='none',dict(worker_active=True,save_success='none',save_error='none'),dict(worker_active=True,save_success='none',save_error='all')),
row(20,'SC-09','D002-RULE','Integrated recursive execution and assurance','Require authenticated native execution, regression, 3 causal analytical and 2 authorised implementation cycles, durable consumption and independent assurance.','auth_invocation native_regression analytical_cycles implementation_cycles durable_return independent_d009',lambda d:d['auth_invocation'] is True and d['native_regression'] is True and d['analytical_cycles']>=3 and d['implementation_cycles']>=2 and d['durable_return'] is True and d['independent_d009'] is True,dict(auth_invocation=True,native_regression=True,analytical_cycles=3,implementation_cycles=2,durable_return=True,independent_d009=True),dict(auth_invocation=True,native_regression=True,analytical_cycles=2,implementation_cycles=2,durable_return=False,independent_d009=True)),
]

def evaluate(c, facts):
    missing=[f for f in c.fields if f not in facts or facts[f] is None]
    if missing:
        return 'HOLD', missing
    try:
        return ('PASS_SCOPED' if c.predicate(facts) else 'FAIL'), []
    except (TypeError, ValueError, KeyError):
        return 'HOLD', ['malformed_evidence']

def run(evidence):
    results=[]
    for c in checks:
        f=evidence['facts'].get(c.id,{})
        status, missing=evaluate(c,f)
        results.append(dict(test_id=c.id,service=c.service,method=c.method,scope=c.scope,result=status,evidence=f,missing=missing,observation=evidence.get('observations',{}).get(c.id,''),testing_improvement=c.improvement,implementation_status='LOCAL_REPLAY_CONTROL_ONLY'))
    return {'scope':'Read-only scoped evidence; not operational acceptance', 'source_identity':evidence['source_identity'], 'totals':{v:sum(r['result']==v for r in results) for v in ('PASS_SCOPED','FAIL','HOLD')},'rows':results}

if __name__=='__main__':
    with open(sys.argv[1],encoding='utf-8') as f: evidence=json.load(f)
    print(json.dumps(run(evidence),indent=2,ensure_ascii=False))
