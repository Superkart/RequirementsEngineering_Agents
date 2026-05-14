from typing import TypedDict, Optional, Annotated
from typing import List
import operator


class REGraphState(TypedDict):
    # Input
    record: dict
    dataset: str  # "nice" or "secreq"

    # Planner outputs
    plan: str

    # Extractor outputs
    draft_prediction: Optional[dict]  # REPrediction as dict before validation

    # Critic outputs
    critique: Optional[str]
    critique_approved: bool

    # Final output
    final_prediction: Optional[dict]

    # Bookkeeping (accumulated across nodes via reducer)
    llm_calls: Annotated[int, operator.add]
    total_tokens: Annotated[int, operator.add]
    iteration: int


class REElicitationState(TypedDict):
    # Input
    project_id: str
    use_case_description: str

    # Planner outputs
    plan: str
    domain: str
    sme_subject: str
    key_quality_attributes: List[str]

    # SME advisory outputs (System 3 only)
    # The SME provides domain knowledge to inform the extractor — not requirements
    sme_advisory: str          # prose guidance for the extractor
    sme_constraints: List[str] # domain-specific constraints/compliance concerns
    sme_patterns: List[str]    # common requirement patterns for this domain

    # Extractor outputs
    draft_requirements: List[dict]

    # Critic outputs
    critique: Optional[str]
    critique_approved: bool

    # Final output
    final_requirements: List[dict]

    # Bookkeeping (accumulated across nodes via reducer)
    llm_calls: Annotated[int, operator.add]
    total_tokens: Annotated[int, operator.add]
    iteration: int
