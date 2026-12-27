from collections import Counter
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import random
import re
from urllib.parse import urlparse

INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"
VALID_RELEVANCE_GRADES = (0, 1, 2, 3)
DEFAULT_RELEVANCE_THRESHOLD = 2

CRITERION_SUPPORTED = "SUPPORTED"
CRITERION_NOT_SUPPORTED = "NOT_SUPPORTED"
CRITERION_NOT_ASSESSABLE = "NOT_ASSESSABLE"


def _is_valid_grade(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value in VALID_RELEVANCE_GRADES


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def normalize_eval_profile_url(raw_url: str | None) -> str | None:
    """Normalize profile URLs (lowercase host, strip query/fragment and trailing slash)."""
    if not raw_url:
        return None
    cleaned = raw_url.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if not parsed.scheme or not parsed.netloc:
        return cleaned.rstrip("/").lower()
    host = parsed.netloc.lower()
    if host == "linkedin.com":
        host = "www.linkedin.com"
    path = parsed.path.rstrip("/")
    return f"https://{host}{path}"


@dataclass(slots=True)
class PrecisionAtKResult:
    k: int
    relevance_threshold: int
    score: float | None
    original_top_k_count: int
    assessable_top_k_count: int
    unassessable_top_k_count: int
    top_k_assessability_coverage: float | None
    effective_denominator: int
    hits: int
    reason: str | None = None


def evaluate_precision_at_k(
    ranked_ids: list[str],
    grades: dict[str, int | str | None],
    *,
    k: int = 5,
    relevance_threshold: int = DEFAULT_RELEVANCE_THRESHOLD,
) -> PrecisionAtKResult:
    """Compute Precision@K for a single query, excluding INSUFFICIENT_INFORMATION / missing labels."""
    if k <= 0:
        return PrecisionAtKResult(
            k=k,
            relevance_threshold=relevance_threshold,
            score=None,
            original_top_k_count=0,
            assessable_top_k_count=0,
            unassessable_top_k_count=0,
            top_k_assessability_coverage=None,
            effective_denominator=0,
            hits=0,
            reason="INVALID_K",
        )

    raw_top_k = ranked_ids[:k]
    original_top_k_count = len(raw_top_k)
    assessable_in_raw = sum(1 for pid in raw_top_k if _is_valid_grade(grades.get(pid)))
    unassessable_in_raw = original_top_k_count - assessable_in_raw
    coverage = round(assessable_in_raw / original_top_k_count, 4) if original_top_k_count > 0 else None

    assessable_ranked = [pid for pid in ranked_ids if _is_valid_grade(grades.get(pid))]
    assessable_top_k = assessable_ranked[:k]
    effective_denominator = len(assessable_top_k)

    if effective_denominator == 0:
        return PrecisionAtKResult(
            k=k,
            relevance_threshold=relevance_threshold,
            score=None,
            original_top_k_count=original_top_k_count,
            assessable_top_k_count=0,
            unassessable_top_k_count=unassessable_in_raw,
            top_k_assessability_coverage=coverage,
            effective_denominator=0,
            hits=0,
            reason="NO_ASSESSABLE_CANDIDATES",
        )

    hits = sum(1 for pid in assessable_top_k if int(grades[pid]) >= relevance_threshold)
    return PrecisionAtKResult(
        k=k,
        relevance_threshold=relevance_threshold,
        score=round(hits / effective_denominator, 4),
        original_top_k_count=original_top_k_count,
        assessable_top_k_count=effective_denominator,
        unassessable_top_k_count=unassessable_in_raw,
        top_k_assessability_coverage=coverage,
        effective_denominator=effective_denominator,
        hits=hits,
        reason=None,
    )


def precision_at_k(ranked_ids: list[str], relevant_ids: set[str], k: int = 5) -> float:
    """Backward-compatible Precision@K helper for binary relevant_ids sets."""
    if k <= 0 or not ranked_ids:
        return 0.0
    top_k = ranked_ids[:k]
    hits = sum(1 for pid in top_k if pid in relevant_ids)
    return round(hits / len(top_k), 4) if len(top_k) < k else round(hits / k, 4)


@dataclass(slots=True)
class NdcgAtKResult:
    k: int
    score: float | None
    assessable_count: int
    unassessable_count: int
    dcg: float
    idcg: float
    reason: str | None = None


def evaluate_ndcg_at_k(
    ranked_ids: list[str],
    grades: dict[str, int | str | None],
    *,
    k: int = 10,
) -> NdcgAtKResult:
    """Compute query-scoped NDCG@K using only assessable 0..3 grades from `ranked_ids`."""
    if k <= 0:
        return NdcgAtKResult(k=k, score=None, assessable_count=0, unassessable_count=len(ranked_ids), dcg=0.0, idcg=0.0, reason="INVALID_K")

    assessable_ranked = [pid for pid in ranked_ids if _is_valid_grade(grades.get(pid))]
    assessable_count = len(assessable_ranked)
    unassessable_count = len(ranked_ids) - assessable_count

    if assessable_count == 0:
        return NdcgAtKResult(
            k=k,
            score=None,
            assessable_count=0,
            unassessable_count=unassessable_count,
            dcg=0.0,
            idcg=0.0,
            reason="NO_ASSESSABLE_CANDIDATES",
        )

    dcg = 0.0
    for idx, pid in enumerate(assessable_ranked[:k], start=1):
        rel = int(grades[pid])
        dcg += (2**rel - 1) / math.log2(idx + 1)

    ideal_rels = sorted((int(grades[pid]) for pid in assessable_ranked), reverse=True)[:k]
    idcg = sum((2**rel - 1) / math.log2(idx + 1) for idx, rel in enumerate(ideal_rels, start=1))

    if idcg == 0.0:
        return NdcgAtKResult(
            k=k,
            score=None,
            assessable_count=assessable_count,
            unassessable_count=unassessable_count,
            dcg=0.0,
            idcg=0.0,
            reason="ZERO_IDCG_ALL_GRADES_ZERO",
        )

    return NdcgAtKResult(
        k=k,
        score=round(dcg / idcg, 4),
        assessable_count=assessable_count,
        unassessable_count=unassessable_count,
        dcg=round(dcg, 6),
        idcg=round(idcg, 6),
        reason=None,
    )


def ndcg_at_k(ranked_ids: list[str], grades: dict[str, int | str | None], k: int = 10) -> float:
    """Backward-compatible NDCG@K returning 0.0 when undefined."""
    res = evaluate_ndcg_at_k(ranked_ids, grades, k=k)
    return res.score if res.score is not None else 0.0


@dataclass(slots=True)
class QueryAggregateEvaluation:
    per_query: dict[str, dict]
    macro_precision_at_5: float | None
    macro_ndcg_at_10: float | None
    evaluable_precision_queries: int
    evaluable_ndcg_queries: int
    skipped_queries: int
    insufficient_label_queries: int
    overall_assessability_coverage: float | None


def evaluate_queries(
    queries: list[dict],
    *,
    precision_k: int = 5,
    ndcg_k: int = 10,
    relevance_threshold: int = DEFAULT_RELEVANCE_THRESHOLD,
) -> QueryAggregateEvaluation:
    """Evaluate multiple search queries independently and compute macro-averages."""
    per_query: dict[str, dict] = {}
    p_scores: list[float] = []
    n_scores: list[float] = []
    skipped = 0
    insufficient_queries = 0
    total_candidates = 0
    total_assessable = 0

    for q in queries:
        qid = str(q["query_id"])
        ranked_ids: list[str] = list(q.get("ranked_ids", []))
        grades: dict[str, int | str | None] = dict(q.get("grades", {}))

        p_res = evaluate_precision_at_k(
            ranked_ids, grades, k=precision_k, relevance_threshold=relevance_threshold
        )
        n_res = evaluate_ndcg_at_k(ranked_ids, grades, k=ndcg_k)

        total_candidates += len(ranked_ids)
        total_assessable += n_res.assessable_count

        if n_res.assessable_count == 0:
            insufficient_queries += 1
        if p_res.score is None and n_res.score is None:
            skipped += 1
        if p_res.score is not None:
            p_scores.append(p_res.score)
        if n_res.score is not None:
            n_scores.append(n_res.score)

        per_query[qid] = {
            "precision_at_k": p_res,
            "ndcg_at_k": n_res,
        }

    macro_p = round(sum(p_scores) / len(p_scores), 4) if p_scores else None
    macro_n = round(sum(n_scores) / len(n_scores), 4) if n_scores else None
    coverage = round(total_assessable / total_candidates, 4) if total_candidates > 0 else None

    return QueryAggregateEvaluation(
        per_query=per_query,
        macro_precision_at_5=macro_p,
        macro_ndcg_at_10=macro_n,
        evaluable_precision_queries=len(p_scores),
        evaluable_ndcg_queries=len(n_scores),
        skipped_queries=skipped,
        insufficient_label_queries=insufficient_queries,
        overall_assessability_coverage=coverage,
    )


@dataclass(slots=True)
class CriterionClassificationResult:
    criterion: str
    positive_class: str
    assessable_support: int
    excluded_not_assessable: int
    model_abstentions: int
    prediction_coverage: float | None
    tp: int
    fp: int
    fn: int
    precision: float | None
    recall: float | None
    f1: float | None
    selective_precision: float | None
    selective_recall: float | None
    selective_f1: float | None


def _safe_prf1(tp: int, fp: int, fn: int) -> tuple[float | None, float | None, float | None]:
    prec = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
    rec = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
    if prec is not None and rec is not None and (prec + rec) > 0:
        f1 = round(2 * prec * rec / (prec + rec), 4)
    elif prec == 0.0 or rec == 0.0:
        f1 = 0.0 if (prec is not None and rec is not None) else None
    else:
        f1 = None
    return prec, rec, f1


def evaluate_criterion_classification(
    human_labels: list[dict[str, str]],
    model_labels: list[dict[str, str]],
    criteria: list[str],
) -> dict[str, CriterionClassificationResult]:
    """Compute criterion-level P/R/F1 excluding human NOT_ASSESSABLE and tracking model abstentions."""
    results: dict[str, CriterionClassificationResult] = {}
    for criterion in criteria:
        assessable_support = 0
        excluded_not_assessable = 0
        model_abstentions = 0
        tp = fp = fn = 0
        sel_tp = sel_fp = sel_fn = 0

        for h_row, m_row in zip(human_labels, model_labels):
            h_val = h_row.get(criterion, CRITERION_NOT_ASSESSABLE)
            m_val = m_row.get(criterion, CRITERION_NOT_ASSESSABLE)

            if h_val == CRITERION_NOT_ASSESSABLE:
                excluded_not_assessable += 1
                continue

            assessable_support += 1
            h_pos = h_val == CRITERION_SUPPORTED

            if m_val == CRITERION_NOT_ASSESSABLE:
                model_abstentions += 1
                if h_pos:
                    fn += 1
                continue

            m_pos = m_val == CRITERION_SUPPORTED
            if h_pos and m_pos:
                tp += 1
                sel_tp += 1
            elif not h_pos and m_pos:
                fp += 1
                sel_fp += 1
            elif h_pos and not m_pos:
                fn += 1
                sel_fn += 1

        prec, rec, f1 = _safe_prf1(tp, fp, fn)
        s_prec, s_rec, s_f1 = _safe_prf1(sel_tp, sel_fp, sel_fn)
        pred_cov = (
            round((assessable_support - model_abstentions) / assessable_support, 4)
            if assessable_support > 0
            else None
        )
        results[criterion] = CriterionClassificationResult(
            criterion=criterion,
            positive_class=CRITERION_SUPPORTED,
            assessable_support=assessable_support,
            excluded_not_assessable=excluded_not_assessable,
            model_abstentions=model_abstentions,
            prediction_coverage=pred_cov,
            tp=tp,
            fp=fp,
            fn=fn,
            precision=prec,
            recall=rec,
            f1=f1,
            selective_precision=s_prec,
            selective_recall=s_rec,
            selective_f1=s_f1,
        )
    return results


def classification_prf1(
    y_true: list[set[str]],
    y_pred: list[set[str]],
    labels: list[str],
) -> dict[str, dict[str, float]]:
    """Backward-compatible multi-label P/R/F1 helper."""
    results: dict[str, dict[str, float]] = {}
    for label in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if label in t and label in p)
        fp = sum(1 for t, p in zip(y_true, y_pred) if label not in t and label in p)
        fn = sum(1 for t, p in zip(y_true, y_pred) if label in t and label not in p)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        results[label] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
        }
    return results


@dataclass(slots=True)
class OrdinalAgreementResult:
    kappa: float | None
    weight_type: str
    total_pairs: int
    paired_assessable_count: int
    unassessable_pair_count: int
    both_unassessable_count: int
    disagreed_assessability_count: int
    reason: str | None = None


def evaluate_ordinal_agreement(
    rater_a: list[int | str | None],
    rater_b: list[int | str | None],
    *,
    num_categories: int = 4,
    weight_type: str = "quadratic",
) -> OrdinalAgreementResult:
    """Compute weighted Cohen's kappa on mutually assessable 0..3 grades, excluding INSUFFICIENT_INFORMATION."""
    if len(rater_a) != len(rater_b) or not rater_a:
        raise ValueError("Rater lists must have equal non-zero length")

    paired_a: list[int] = []
    paired_b: list[int] = []
    both_unassessable = 0
    disagreed_assessability = 0

    for a, b in zip(rater_a, rater_b):
        a_ok = isinstance(a, int) and not isinstance(a, bool) and 0 <= a < num_categories
        b_ok = isinstance(b, int) and not isinstance(b, bool) and 0 <= b < num_categories
        if a_ok and b_ok:
            paired_a.append(int(a))
            paired_b.append(int(b))
        elif not a_ok and not b_ok:
            both_unassessable += 1
        else:
            disagreed_assessability += 1

    unassessable_pairs = both_unassessable + disagreed_assessability
    n = len(paired_a)
    if n == 0:
        return OrdinalAgreementResult(
            kappa=None,
            weight_type=weight_type,
            total_pairs=len(rater_a),
            paired_assessable_count=0,
            unassessable_pair_count=unassessable_pairs,
            both_unassessable_count=both_unassessable,
            disagreed_assessability_count=disagreed_assessability,
            reason="NO_MUTUALLY_ASSESSABLE_PAIRS",
        )

    obs = [[0] * num_categories for _ in range(num_categories)]
    for a, b in zip(paired_a, paired_b):
        obs[a][b] += 1

    hist_a = [sum(obs[i]) for i in range(num_categories)]
    hist_b = [sum(obs[i][j] for i in range(num_categories)) for j in range(num_categories)]

    num = 0.0
    den = 0.0
    for i in range(num_categories):
        for j in range(num_categories):
            if weight_type == "quadratic":
                w = ((i - j) ** 2) / ((num_categories - 1) ** 2)
            else:
                w = abs(i - j) / (num_categories - 1)
            expected = (hist_a[i] * hist_b[j]) / n
            num += w * obs[i][j]
            den += w * expected

    if den == 0.0:
        return OrdinalAgreementResult(
            kappa=None,
            weight_type=weight_type,
            total_pairs=len(rater_a),
            paired_assessable_count=n,
            unassessable_pair_count=unassessable_pairs,
            both_unassessable_count=both_unassessable,
            disagreed_assessability_count=disagreed_assessability,
            reason="ZERO_EXPECTED_DISAGREEMENT_VARIANCE",
        )

    return OrdinalAgreementResult(
        kappa=round(1.0 - (num / den), 4),
        weight_type=weight_type,
        total_pairs=len(rater_a),
        paired_assessable_count=n,
        unassessable_pair_count=unassessable_pairs,
        both_unassessable_count=both_unassessable,
        disagreed_assessability_count=disagreed_assessability,
        reason=None,
    )


def weighted_cohens_kappa(
    rater_a: list[int | str | None],
    rater_b: list[int | str | None],
    *,
    num_categories: int = 4,
    weight_type: str = "quadratic",
) -> float | None:
    """Compute weighted Cohen's kappa safely, excluding INSUFFICIENT_INFORMATION pairs."""
    res = evaluate_ordinal_agreement(
        rater_a, rater_b, num_categories=num_categories, weight_type=weight_type
    )
    if res.kappa is None and res.reason == "ZERO_EXPECTED_DISAGREEMENT_VARIANCE":
        return 1.0
    return res.kappa


@dataclass(slots=True)
class CategoricalAgreementResult:
    kappa: float | None
    observed_agreement: float
    total_pairs: int
    categories: tuple[str, ...]
    reason: str | None = None


def categorical_cohens_kappa(
    rater_a: list[str],
    rater_b: list[str],
    *,
    categories: tuple[str, ...] = (
        CRITERION_SUPPORTED,
        CRITERION_NOT_SUPPORTED,
        CRITERION_NOT_ASSESSABLE,
    ),
) -> CategoricalAgreementResult:
    """Compute unweighted categorical Cohen's kappa for nominal criterion labels."""
    if len(rater_a) != len(rater_b) or not rater_a:
        raise ValueError("Rater lists must have equal non-zero length")

    n = len(rater_a)
    po = sum(1 for a, b in zip(rater_a, rater_b) if a == b) / n
    counts_a = Counter(rater_a)
    counts_b = Counter(rater_b)
    pe = sum((counts_a[c] / n) * (counts_b[c] / n) for c in categories)

    if math.isclose(1.0 - pe, 0.0):
        return CategoricalAgreementResult(
            kappa=None,
            observed_agreement=round(po, 4),
            total_pairs=n,
            categories=categories,
            reason="ZERO_EXPECTED_DISAGREEMENT_VARIANCE",
        )
    return CategoricalAgreementResult(
        kappa=round((po - pe) / (1.0 - pe), 4),
        observed_agreement=round(po, 4),
        total_pairs=n,
        categories=categories,
        reason=None,
    )


def _identity_aliases(rec: dict, idx: int, *, include_org: bool, group_by: str) -> list[str]:
    if group_by == "query":
        qid = (rec.get("query_id") or rec.get("phrase") or "").strip().lower()
        return [f"query:{qid or idx}"]

    aliases: list[str] = []
    pid = str(rec.get("person_id") or "").strip()
    if pid:
        aliases.append(f"person:{pid}")
    prov = str(rec.get("provider_person_id") or "").strip()
    if prov:
        aliases.append(f"provider:{prov}")
    url = normalize_eval_profile_url(rec.get("canonical_profile_url"))
    if url:
        aliases.append(f"url:{url}")
    if include_org:
        org = re.sub(r"\s+", " ", str(rec.get("organisation") or "").strip().lower())
        if org:
            aliases.append(f"org:{org}")
    if not aliases:
        aliases.append(f"anon:{idx}")
    return aliases


def build_identity_components(
    records: list[dict],
    *,
    group_by: str = "person",
) -> list[list[dict]]:
    """Construct connected identity components using Union-Find across identity aliases."""
    n = len(records)
    if n == 0:
        return []

    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    include_org = group_by == "organisation"
    alias_owner: dict[str, int] = {}

    for idx, rec in enumerate(records):
        for alias in _identity_aliases(rec, idx, include_org=include_org, group_by=group_by):
            if alias in alias_owner:
                union(idx, alias_owner[alias])
            else:
                alias_owner[alias] = idx

    comp_map: dict[int, list[dict]] = {}
    for idx, rec in enumerate(records):
        comp_map.setdefault(find(idx), []).append(rec)

    components = list(comp_map.values())
    components.sort(
        key=lambda comp: sorted(
            _identity_aliases(comp[0], 0, include_org=include_org, group_by=group_by)
        )[0]
    )
    return components


@dataclass(slots=True)
class GroupSplitReport:
    status: str  # "OK" | "UNUSABLE_SPLIT"
    group_by: str
    dev_split: list[dict] = field(default_factory=list)
    eval_split: list[dict] = field(default_factory=list)
    component_count: int = 0
    component_sizes: list[int] = field(default_factory=list)
    largest_component_size: int = 0
    dev_group_count: int = 0
    eval_group_count: int = 0
    duplicate_identity_leakage_count: int = 0
    organisation_overlap_count: int = 0
    query_overlap_count: int = 0
    reason: str | None = None


def _extract_person_tokens(records: list[dict]) -> set[str]:
    tokens: set[str] = set()
    for r in records:
        pid = str(r.get("person_id") or "").strip()
        if pid:
            tokens.add(f"person:{pid}")
        prov = str(r.get("provider_person_id") or "").strip()
        if prov:
            tokens.add(f"provider:{prov}")
        url = normalize_eval_profile_url(r.get("canonical_profile_url"))
        if url:
            tokens.add(f"url:{url}")
    return tokens


def split_dev_eval_safely(
    records: list[dict],
    *,
    dev_ratio: float = 0.20,
    seed: int = 42,
    group_by: str = "person",
) -> GroupSplitReport:
    """Split records deterministically by connected identity components with leakage diagnostics."""
    components = build_identity_components(records, group_by=group_by)
    comp_sizes = [len(c) for c in components]
    largest = max(comp_sizes) if comp_sizes else 0

    if len(components) < 2:
        return GroupSplitReport(
            status="UNUSABLE_SPLIT",
            group_by=group_by,
            component_count=len(components),
            component_sizes=comp_sizes,
            largest_component_size=largest,
            reason="FEWER_THAN_TWO_COMPONENTS",
        )

    shuffled = list(components)
    rng = random.Random(seed)
    rng.shuffle(shuffled)

    target_dev = max(1, int(round(len(records) * dev_ratio)))
    dev_groups: list[list[dict]] = []
    eval_groups: list[list[dict]] = []
    dev_count = 0

    for idx, comp in enumerate(shuffled):
        remaining = len(shuffled) - idx - 1
        if dev_count < target_dev and (remaining >= 1 or len(eval_groups) > 0):
            dev_groups.append(comp)
            dev_count += len(comp)
        else:
            eval_groups.append(comp)

    dev_split = [r for g in dev_groups for r in g]
    eval_split = [r for g in eval_groups for r in g]

    if not dev_split or not eval_split:
        return GroupSplitReport(
            status="UNUSABLE_SPLIT",
            group_by=group_by,
            component_count=len(components),
            component_sizes=comp_sizes,
            largest_component_size=largest,
            reason="EMPTY_PARTITION_AFTER_GROUPING",
        )

    dev_tokens = _extract_person_tokens(dev_split)
    eval_tokens = _extract_person_tokens(eval_split)
    leakage_count = len(dev_tokens & eval_tokens)

    dev_orgs = {str(r.get("organisation") or "").strip().lower() for r in dev_split if r.get("organisation")}
    eval_orgs = {str(r.get("organisation") or "").strip().lower() for r in eval_split if r.get("organisation")}
    dev_queries = {str(r.get("query_id") or r.get("phrase") or "").strip().lower() for r in dev_split if r.get("query_id") or r.get("phrase")}
    eval_queries = {str(r.get("query_id") or r.get("phrase") or "").strip().lower() for r in eval_split if r.get("query_id") or r.get("phrase")}

    return GroupSplitReport(
        status="OK",
        group_by=group_by,
        dev_split=dev_split,
        eval_split=eval_split,
        component_count=len(components),
        component_sizes=comp_sizes,
        largest_component_size=largest,
        dev_group_count=len(dev_groups),
        eval_group_count=len(eval_groups),
        duplicate_identity_leakage_count=leakage_count,
        organisation_overlap_count=len(dev_orgs & eval_orgs),
        query_overlap_count=len(dev_queries & eval_queries),
        reason=None,
    )


def group_split_dev_eval(
    records: list[dict],
    *,
    dev_ratio: float = 0.20,
    seed: int = 42,
    group_by: str = "organisation",
) -> tuple[list[dict], list[dict]]:
    """Connected-component dev/eval split; defaults to organisation+person grouping for backwards compatibility."""
    if not records:
        return [], []
    report = split_dev_eval_safely(records, dev_ratio=dev_ratio, seed=seed, group_by=group_by)
    if report.status != "OK":
        raise ValueError(f"Cannot produce defensible split: {report.reason}")
    return report.dev_split, report.eval_split


@dataclass(slots=True)
class TfidfDevVectorizer:
    """TF-IDF vocabulary and IDF weights fit strictly on the development split."""
    n_docs: int
    doc_freq: dict[str, int]


def _profile_text(p: dict) -> str:
    return " ".join(
        str(p.get(f) or "")
        for f in ("current_role", "headline", "organisation", "experience_summary", "about", "school_related_evidence")
    )


def fit_tfidf_baseline_on_dev(dev_profiles: list[dict]) -> TfidfDevVectorizer:
    df: Counter[str] = Counter()
    for p in dev_profiles:
        tokens = set(_tokenize(_profile_text(p)))
        for tok in tokens:
            df[tok] += 1
    return TfidfDevVectorizer(n_docs=max(1, len(dev_profiles)), doc_freq=dict(df))


def score_tfidf_with_vectorizer(
    vectorizer: TfidfDevVectorizer,
    profiles: list[dict],
    query: str,
) -> dict[str, float]:
    n_docs = vectorizer.n_docs
    df = vectorizer.doc_freq
    q_tokens = _tokenize(query)
    q_tf = Counter(q_tokens)
    q_vec = {
        t: (cnt / max(1, len(q_tokens))) * math.log((n_docs + 1) / (df.get(t, 0) + 1) + 1)
        for t, cnt in q_tf.items()
    }
    q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0

    scores: dict[str, float] = {}
    for p in profiles:
        pid = p["person_id"]
        tokens = _tokenize(_profile_text(p))
        if not tokens:
            scores[pid] = 0.0
            continue
        tf = Counter(tokens)
        d_vec = {
            t: (cnt / len(tokens)) * math.log((n_docs + 1) / (df.get(t, 0) + 1) + 1)
            for t, cnt in tf.items()
        }
        d_norm = math.sqrt(sum(v * v for v in d_vec.values())) or 1.0
        dot = sum(q_vec[t] * d_vec.get(t, 0.0) for t in q_vec)
        scores[pid] = round(dot / (q_norm * d_norm), 6)
    return scores


def tfidf_keyword_baseline_scores(profiles: list[dict], query: str) -> dict[str, float]:
    """Pure-Python TF-IDF cosine baseline (fits IDF on supplied profiles when no dev vectorizer is passed)."""
    vec = fit_tfidf_baseline_on_dev(profiles)
    return score_tfidf_with_vectorizer(vec, profiles, query)


@dataclass(slots=True)
class EvaluationReport:
    status: str  # "COMPLETED" | "INSUFFICIENT_DATA" | "READY"
    dataset_size: int
    dev_size: int
    eval_size: int
    metrics: dict
    limitations: list[str]


def load_and_check_eval_dataset(eval_file: Path) -> EvaluationReport:
    """Load held-out evaluation dataset without fabricating labels if missing or empty."""
    if not eval_file.exists():
        return EvaluationReport(
            status="INSUFFICIENT_DATA",
            dataset_size=0,
            dev_size=0,
            eval_size=0,
            metrics={},
            limitations=[
                f"Evaluation dataset not found at {eval_file}.",
                "No benchmark metrics can be reported until compliant human-labelled profiles are curated.",
            ],
        )

    data = json.loads(eval_file.read_text(encoding="utf-8"))
    records = data.get("profiles", [])
    if not records:
        return EvaluationReport(
            status="INSUFFICIENT_DATA",
            dataset_size=0,
            dev_size=0,
            eval_size=0,
            metrics={},
            limitations=["Evaluation dataset contains 0 labelled profiles."],
        )

    split = split_dev_eval_safely(records, group_by="person")
    return EvaluationReport(
        status="READY" if split.status == "OK" else "INSUFFICIENT_DATA",
        dataset_size=len(records),
        dev_size=len(split.dev_split),
        eval_size=len(split.eval_split),
        metrics={},
        limitations=["Exploratory pilot dataset; small-sample confidence intervals apply."],
    )
