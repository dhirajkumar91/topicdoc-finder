from typing import Literal

from pydantic import BaseModel, Field, validator, root_validator


RESEARCH_DIMENSIONS = {
    "architectural": "Architectural",
    "algorithmic": "Algorithmic / Model",
    "methodological": "Methodological",
    "dataset": "Dataset / Data",
    "evaluation": "Evaluation / Benchmarking",
    "scalability": "Scalability / Performance",
    "security": "Security / Privacy",
    "explainability": "Explainability / Fairness",
    "application": "Application / Domain",
    "theoretical": "Theoretical / Conceptual",
    "integration": "Integration / Interoperability",
    "reproducibility": "Reproducibility / Validation",
}


class GapDiscoveryConfig(BaseModel):
    enabled: bool = True

    dimensions: list[str] = Field(
        default_factory=lambda: list(RESEARCH_DIMENSIONS.keys())
    )

    selection_mode: Literal["all", "custom"] = "all"

    @validator("dimensions")
    def validate_dimensions(cls, dimensions):
        if not dimensions:
            raise ValueError("Select at least one research dimension.")

        unknown = [
            dimension for dimension in dimensions
            if dimension not in RESEARCH_DIMENSIONS
        ]

        if unknown:
            raise ValueError(f"Unknown research dimensions: {unknown}")

        # Remove duplicates while preserving order.
        return list(dict.fromkeys(dimensions))


class MultiDimensionalConfig(BaseModel):
    enabled: bool = True

    strategy: Literal["automatic", "manual"] = "automatic"

    combinations: list[list[str]] = Field(default_factory=list)

    @validator("combinations")
    def validate_combinations(cls, combinations):
        for combination in combinations:
            if len(combination) < 2:
                raise ValueError(
                    "Each combination must contain at least two dimensions."
                )

            if len(combination) != len(set(combination)):
                raise ValueError(
                    "Duplicate dimensions are not allowed in a combination."
                )

        return combinations


class ResearchGapConfig(BaseModel):
    gap_discovery: GapDiscoveryConfig

    multi_dimensional_investigation: MultiDimensionalConfig

    minimum_gap_target: int = Field(default=4, ge=1, le=100)

    @root_validator(skip_on_failure=True)
    def validate_configuration(cls, values):
        discovery = values.get("gap_discovery")
        multi = values.get("multi_dimensional_investigation")

        if discovery and multi:
            selected = set(discovery.dimensions)

            if multi.strategy == "manual" and multi.enabled:
                if not multi.combinations:
                    raise ValueError(
                        "Manual strategy requires at least one combination."
                    )

                for combination in multi.combinations:
                    invalid = set(combination) - selected

                    if invalid:
                        raise ValueError(
                            f"Combinations contain unselected dimensions: "
                            f"{sorted(invalid)}"
                        )

        return values