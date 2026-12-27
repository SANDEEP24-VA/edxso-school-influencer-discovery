from pathlib import Path
import pytest

from app.ml.evaluation import (
    CRITERION_NOT_ASSESSABLE,
    CRITERION_NOT_SUPPORTED,
    CRITERION_SUPPORTED,
    INSUFFICIENT_INFORMATION,
    categorical_cohens_kappa,
    classification_prf1,
    evaluate_criterion_classification,
    evaluate_ndcg_at_k,
    evaluate_ordinal_agreement,
    evaluate_precision_at_k,
    evaluate_queries,
    fit_tfidf_baseline_on_dev,
    group_split_dev_eval,
    load_and_check_eval_dataset,
    ndcg_at_k,
    precision_at_k,
    score_tfidf_with_vectorizer,
    split_dev_eval_safely,
    tfidf_keyword_baseline_scores,
    weighted_cohens_kappa,
)


def test_ranking_and_classification_metrics():
    ranked = ["p1", "p2", "p3", "p4", "p5"]
    relevant = {"p1", "p3", "p5"}
    assert precision_at_k(ranked, relevant, k=5) == 0.6

    grades = {"p1": 3, "p2": 0, "p3": 2, "p4": 0, "p5": 1}
    ndcg = ndcg_at_k(ranked, grades, k=5)
    assert 0.8 < ndcg <= 1.0

    prf = classification_prf1(
        y_true=[{"leadership", "consulting"}, {"commercial"}, {"consulting"}],
        y_pred=[{"leadership"}, {"commercial", "consulting"}, {"consulting"}],
        labels=["leadership", "consulting", "commercial"],
    )
    assert prf["leadership"]["precision"] == 1.0
    assert prf["leadership"]["recall"] == 1.0
    assert prf["consulting"]["recall"] == 0.5


def test_weighted_cohens_kappa_and_tfidf_baseline():
    kappa = weighted_cohens_kappa([0, 1, 2, 3, 2], [0, 1, 2, 3, 3])
    assert 0.8 < kappa <= 1.0

    profiles = [
        {"person_id": "1", "current_role": "K12 School Principal", "headline": "K12 B2B Sales partner"},
        {"person_id": "2", "current_role": "FinTech Engineer", "headline": "Distributed systems"},
    ]
    scores = tfidf_keyword_baseline_scores(profiles, "K12 B2B Sales")
    assert scores["1"] > scores["2"]


def test_group_split_prevents_org_leakage_and_handles_missing_eval_file(tmp_path: Path):
    records = [
        {"person_id": "1", "organisation": "OrgA"},
        {"person_id": "2", "organisation": "OrgA"},
        {"person_id": "3", "organisation": "OrgB"},
        {"person_id": "4", "organisation": "OrgC"},
        {"person_id": "5", "organisation": "OrgD"},
    ]
    dev, ev = group_split_dev_eval(records, dev_ratio=0.20, seed=42)
    dev_orgs = {r["organisation"] for r in dev}
    ev_orgs = {r["organisation"] for r in ev}
    assert dev_orgs.isdisjoint(ev_orgs)

    report = load_and_check_eval_dataset(tmp_path / "missing.json")
    assert report.status == "INSUFFICIENT_DATA"
    assert report.dataset_size == 0


def test_precision_at_k_excludes_insufficient_and_missing_labels_and_uses_threshold():
    ranked = ["p1", "p2", "p3", "p4", "p5"]
    grades = {
        "p1": 3,
        "p2": INSUFFICIENT_INFORMATION,
        "p3": 1,
        # p4 missing
        "p5": 2,
    }
    res = evaluate_precision_at_k(ranked, grades, k=5, relevance_threshold=2)
    assert res.original_top_k_count == 5
    assert res.assessable_top_k_count == 3
    assert res.unassessable_top_k_count == 2
    assert res.top_k_assessability_coverage == 0.6
    assert res.effective_denominator == 3
    assert res.hits == 2
    assert res.score == round(2 / 3, 4)

    # Higher threshold (>= 3)
    res_strict = evaluate_precision_at_k(ranked, grades, k=5, relevance_threshold=3)
    assert res_strict.hits == 1
    assert res_strict.score == round(1 / 3, 4)

    # All unassessable -> undefined
    res_none = evaluate_precision_at_k(["p2", "p4"], grades, k=5)
    assert res_none.score is None
    assert res_none.reason == "NO_ASSESSABLE_CANDIDATES"


def test_ndcg_query_scoped_ideal_ranking_and_zero_idcg():
    # Grades dict includes a grade=3 candidate from ANOTHER query ("other_q_p99")
    grades = {
        "q1_p1": 2,
        "q1_p2": INSUFFICIENT_INFORMATION,
        "q1_p3": 1,
        "other_q_p99": 3,
    }
    res = evaluate_ndcg_at_k(["q1_p1", "q1_p2", "q1_p3"], grades, k=10)
    # Ideal order within q1 is [2, 1], which matches AI order [q1_p1, q1_p3] -> 1.0
    assert res.assessable_count == 2
    assert res.unassessable_count == 1
    assert res.score == 1.0

    # Zero IDCG (all assessable grades are 0) -> undefined, not 0.0
    zero_res = evaluate_ndcg_at_k(["a", "b"], {"a": 0, "b": 0}, k=10)
    assert zero_res.score is None
    assert zero_res.reason == "ZERO_IDCG_ALL_GRADES_ZERO"


def test_multi_query_macro_aggregation_skips_undefined_without_zeroing():
    agg = evaluate_queries(
        [
            {"query_id": "q1", "ranked_ids": ["a", "b"], "grades": {"a": 3, "b": 0}},
            {"query_id": "q2", "ranked_ids": ["c", "d"], "grades": {"c": 0, "d": 0}},  # P@5=0.0, NDCG=None (zero IDCG)
            {"query_id": "q3", "ranked_ids": ["e"], "grades": {"e": INSUFFICIENT_INFORMATION}},  # skipped
        ]
    )
    assert agg.evaluable_precision_queries == 2
    assert agg.evaluable_ndcg_queries == 1
    assert agg.skipped_queries == 1
    assert agg.insufficient_label_queries == 1
    assert agg.macro_precision_at_5 == 0.25  # mean(0.5, 0.0)
    assert agg.macro_ndcg_at_10 == 1.0  # q2 undefined NDCG excluded, not converted to 0.0
    assert agg.overall_assessability_coverage == 0.8  # 4/5


def test_classification_excludes_human_not_assessable_and_tracks_abstention():
    human = [
        {"leadership": CRITERION_SUPPORTED},
        {"leadership": CRITERION_SUPPORTED},
        {"leadership": CRITERION_NOT_SUPPORTED},
        {"leadership": CRITERION_NOT_ASSESSABLE},
    ]
    model = [
        {"leadership": CRITERION_SUPPORTED},
        {"leadership": CRITERION_NOT_ASSESSABLE},  # model abstention on human-assessable positive
        {"leadership": CRITERION_NOT_SUPPORTED},
        {"leadership": CRITERION_SUPPORTED},  # excluded because human is NOT_ASSESSABLE
    ]
    res = evaluate_criterion_classification(human, model, ["leadership"])["leadership"]
    assert res.excluded_not_assessable == 1
    assert res.assessable_support == 3
    assert res.model_abstentions == 1
    assert res.prediction_coverage == round(2 / 3, 4)
    assert res.tp == 1
    assert res.fp == 0
    assert res.fn == 1  # abstention counts as miss in end-to-end recall
    assert res.precision == 1.0
    assert res.recall == 0.5
    assert res.selective_recall == 1.0


def test_kappa_with_insufficient_information_and_categorical_agreement():
    rater_a = [3, 2, INSUFFICIENT_INFORMATION, 0, INSUFFICIENT_INFORMATION]
    rater_b = [3, 1, 2, 0, INSUFFICIENT_INFORMATION]
    ord_res = evaluate_ordinal_agreement(rater_a, rater_b)
    assert ord_res.paired_assessable_count == 3
    assert ord_res.both_unassessable_count == 1
    assert ord_res.disagreed_assessability_count == 1
    assert ord_res.kappa is not None
    assert weighted_cohens_kappa(rater_a, rater_b) == ord_res.kappa

    # All unassessable -> None without raising
    none_res = evaluate_ordinal_agreement([INSUFFICIENT_INFORMATION], [INSUFFICIENT_INFORMATION])
    assert none_res.kappa is None
    assert none_res.reason == "NO_MUTUALLY_ASSESSABLE_PAIRS"
    assert weighted_cohens_kappa([INSUFFICIENT_INFORMATION], [INSUFFICIENT_INFORMATION]) is None

    cat_res = categorical_cohens_kappa(
        [CRITERION_SUPPORTED, CRITERION_NOT_SUPPORTED, CRITERION_NOT_ASSESSABLE, CRITERION_SUPPORTED],
        [CRITERION_SUPPORTED, CRITERION_NOT_SUPPORTED, CRITERION_NOT_SUPPORTED, CRITERION_SUPPORTED],
    )
    assert cat_res.observed_agreement == 0.75
    assert cat_res.kappa is not None


def test_identity_leakage_prevention_across_urls_provider_ids_and_changing_orgs():
    records = [
        # Same person across 3 records: changing org, canonical URL variant, and second provider ID
        {"person_id": "p1", "canonical_profile_url": "https://linkedin.com/in/asha-rao/", "provider_person_id": "prov-1", "organisation": "School A", "query_id": "q1"},
        {"person_id": "", "canonical_profile_url": "https://www.linkedin.com/in/asha-rao?trk=feed", "provider_person_id": "prov-2", "organisation": "School B", "query_id": "q2"},
        {"person_id": "p1_alt", "canonical_profile_url": None, "provider_person_id": "prov-2", "organisation": "", "query_id": "q3"},
        # Separate people with missing optional fields
        {"person_id": "p2", "organisation": "School C", "query_id": "q1"},
        {"person_id": "p3", "organisation": "School D", "query_id": "q2"},
        {"person_id": "", "canonical_profile_url": None, "provider_person_id": None, "query_id": "q3"},
        {"person_id": "p4", "organisation": "School E", "query_id": "q1"},
    ]
    r1 = split_dev_eval_safely(records, dev_ratio=0.20, seed=42, group_by="person")
    r2 = split_dev_eval_safely(records, dev_ratio=0.20, seed=42, group_by="person")
    assert r1.status == "OK"
    assert r1.duplicate_identity_leakage_count == 0
    assert r1.largest_component_size == 3
    assert [x.get("query_id") for x in r1.dev_split] == [x.get("query_id") for x in r2.dev_split]  # deterministic

    # Verify all 3 connected records for Asha Rao landed in the SAME partition
    asha_in_dev = sum(1 for r in r1.dev_split if r.get("query_id") and r.get("person_id") in {"p1", "", "p1_alt"} and r.get("organisation") in {"School A", "School B", ""})
    assert asha_in_dev in (0, 3)

    # Unusable split (< 2 components)
    single = [{"person_id": "p1"}, {"person_id": "p1", "organisation": "Other"}]
    unusable = split_dev_eval_safely(single, group_by="person")
    assert unusable.status == "UNUSABLE_SPLIT"
    assert unusable.reason == "FEWER_THAN_TWO_COMPONENTS"
    with pytest.raises(ValueError):
        group_split_dev_eval(single, group_by="person")


def test_tfidf_dev_only_fitting_prevents_eval_vocabulary_leakage():
    dev = [{"person_id": "d1", "current_role": "K12 School Principal"}]
    ev = [{"person_id": "e1", "current_role": "UnseenEvalOnlyToken Principal"}]
    vec = fit_tfidf_baseline_on_dev(dev)
    assert "unseenevalonlytoken" not in vec.doc_freq
    scores = score_tfidf_with_vectorizer(vec, ev, "Principal")
    assert scores["e1"] > 0.0
