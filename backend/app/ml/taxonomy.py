from dataclasses import dataclass

TAXONOMY_VERSION = "persona_taxonomy_v1"


@dataclass(frozen=True, slots=True)
class PersonaCategory:
    persona_id: str
    label: str
    criterion_key: str
    description: str
    reference_text: str
    positive_examples: tuple[str, ...]
    negative_examples: tuple[str, ...]


PERSONA_CATEGORIES: tuple[PersonaCategory, ...] = (
    PersonaCategory(
        persona_id="school_leadership_ownership",
        label="School Leadership and Ownership",
        criterion_key="leadership",
        description="Current or former K12 school principals, vice principals, directors, owners, trustees, and board members.",
        reference_text=(
            "K12 School Principal, Former Principal, Vice Principal, School Director, "
            "School Owner, Managing Trustee, Board Member of a K12 school or school trust."
        ),
        positive_examples=(
            "Managing Trustee & Founder of a 5-school K12 group",
            "12 years as CBSE School Principal",
        ),
        negative_examples=(
            "Software engineer at a consumer app",
            "K12 classroom teacher with no leadership or ownership role",
        ),
    ),
    PersonaCategory(
        persona_id="multi_school_consulting_advisory",
        label="Multi-School Consultants and Advisors",
        criterion_key="consulting",
        description="Independent education consultants, school advisors, and professionals advising multiple schools or school chains.",
        reference_text=(
            "Independent K12 Education Consultant, School Advisor, advises multiple schools, "
            "school networks, or education trusts on curriculum, operations, and partnerships."
        ),
        positive_examples=(
            "Independent K12 School Consultant advising 14 schools",
            "Principal Advisor across regional school chains",
        ),
        negative_examples=(
            "Single-subject tutor",
            "Corporate HR consultant outside education",
        ),
    ),
    PersonaCategory(
        persona_id="school_decision_maker_relationships",
        label="School Decision-Maker Relationships",
        criterion_key="relationships",
        description="Professionals with demonstrable working relationships with school principals, directors, trustees, and procurement heads.",
        reference_text=(
            "Partners closely with school principals, school directors, trustees, and institutional "
            "decision-makers across K12 schools."
        ),
        positive_examples=(
            "Partners with 30+ school directors across the state",
            "Works directly with school procurement heads and trustees",
        ),
        negative_examples=(
            "General LinkedIn user commenting 'Agreed!'",
        ),
    ),
    PersonaCategory(
        persona_id="education_entrepreneurship",
        label="Education Entrepreneurs",
        criterion_key="entrepreneurship",
        description="Founders, co-founders, and operators of K12 ventures, school networks, or EdTech startups.",
        reference_text=(
            "Education Entrepreneur, EdTech Founder, Co-Founder of a K12 venture or school network."
        ),
        positive_examples=(
            "Co-Founder of EduBridge K12 Ventures",
            "Founder of a multi-school EdTech platform",
        ),
        negative_examples=(
            "Founder of a fintech or logistics startup",
        ),
    ),
    PersonaCategory(
        persona_id="k12_b2b_commercial",
        label="K12 B2B Commercial Professionals",
        criterion_key="commercial",
        description="K12 institutional sales, school partnerships, and B2B EdTech business development professionals.",
        reference_text=(
            "K12 B2B Sales, Institutional School Partnerships, B2B EdTech Business Development, "
            "K12 school procurement and vendor partnerships."
        ),
        positive_examples=(
            "K12 B2B institutional partnerships lead",
            "Evaluates and manages B2B EdTech vendor partnerships for schools",
        ),
        negative_examples=(
            "Enterprise FinTech SaaS Account Executive",
        ),
    ),
)

SPECIFIC_INDICATORS: tuple[str, ...] = (
    "current_or_former_principal",
    "vice_principal",
    "school_director",
    "school_owner",
    "trustee",
    "board_member",
    "education_consultant",
    "school_advisor",
    "multi_school_professional",
    "education_entrepreneur",
    "school_network_executive",
    "school_partnerships_professional",
    "k12_institutional_sales_professional",
    "school_procurement_decision_maker",
)

INDICATOR_TO_CRITERION: dict[str, str] = {
    "current_or_former_principal": "leadership",
    "vice_principal": "leadership",
    "school_director": "leadership",
    "school_owner": "leadership",
    "trustee": "leadership",
    "board_member": "leadership",
    "education_consultant": "consulting",
    "school_advisor": "consulting",
    "multi_school_professional": "consulting",
    "school_network_executive": "consulting",
    "education_entrepreneur": "entrepreneurship",
    "school_partnerships_professional": "relationships",
    "k12_institutional_sales_professional": "commercial",
    "school_procurement_decision_maker": "commercial",
}
