from governance_demo.core import Governance, Policy


def test_lifecycle_and_cost(tmp_path):
    db=Governance(tmp_path/'ledger.sqlite')
    db.register('1')
    assert db.versions()[0]['status']=='pending'
    db.approve('1','reviewer@contoso.com')
    rate=Policy(input_per_million=1,output_per_million=2)
    assert db.record_usage('1','sales',100,200,rate)==0.0005
    db.retire('1')
    assert db.versions()[0]['status']=='retired'
