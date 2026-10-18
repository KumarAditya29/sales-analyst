"""Access comes before a question back or a "no definition" (eval Q6 and Q23). Nothing is revealed that the denial would not reveal."""
import pytest

from app.mapper.fake import FakeMapper
from app.mapper.schema import Filter, MapperOutput
from app.service import AnalystService


@pytest.fixture(scope="module")
def shared():
    from app.access.permissions import AccessPolicy
    from app.mapper.known_values import load_known_values
    from app.semantic.catalog import load_catalog
    return load_catalog(), AccessPolicy.from_warehouse(), load_known_values()


def svc_for(shared, tmp_path, canned):
    cat, policy, known = shared
    return AnalystService(FakeMapper(canned), catalog=cat, policy=policy, known=known,
                          requests_path=tmp_path / "r.jsonl", audit_path=tmp_path / "a.jsonl"), policy


def user(policy, role, **attrs):
    return next(u.user_id for u in policy.users.values() if u.role == role and all(getattr(u, k) == v for k, v in attrs.items()))


def test_clarify_for_a_place_outside_scope_is_a_denial_first(shared, tmp_path):
    q = "sell-through in Brazil South by month"
    clarify = MapperOutput(kind="clarify", metric_ids=["sell_through_ratio"], group_by=["month"],
                           filters=[Filter(dim="sub_region", values=["BR-South"])], clarify_question="Which period?")
    svc, policy = svc_for(shared, tmp_path, {q: clarify})
    a = svc.ask(user(policy, "Territory Manager", territory="BR-C01"), q)
    assert a.status == "denied" and "BR-C01" in " ".join(a.can_ask + [a.sentence]) and a.request_id
    # the same question from someone allowed to see Brazil South is still asked back
    b = svc.ask(user(policy, "Regional Sales Manager", sub_region="BR-South"), q)
    assert b.status == "clarify"


def test_no_definition_for_a_measure_the_role_cannot_see_is_a_denial(shared, tmp_path):
    q = "what is the target achievement of my distributors in FY26 Q1?"
    nodef = MapperOutput(kind="unsupported", requested_concept="distributor target achievement", unsupported_reason="targets are per territory")
    svc, policy = svc_for(shared, tmp_path, {q: nodef})
    a = svc.ask(user(policy, "Key Account Manager"), q)  # doc 07 and the matrix: a Key Account Manager does not see Targets
    assert a.status == "denied" and "no access to targets" in a.sentence
    # a role that does see targets still gets the honest "no governed definition"
    b = svc.ask(user(policy, "Regional Sales Manager", sub_region="BR-South"), q)
    assert b.status == "declined" and b.request_id


def test_an_undefined_measure_nobody_restricts_is_still_declined(shared, tmp_path):
    q = "gross margin by product"
    nodef = MapperOutput(kind="unsupported", requested_concept="gross margin", unsupported_reason="not defined")
    svc, policy = svc_for(shared, tmp_path, {q: nodef})
    a = svc.ask(user(policy, "Global Finance Controller"), q)
    assert a.status == "declined" and a.request_id
