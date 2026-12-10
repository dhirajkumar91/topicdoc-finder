import json

from pathlib import Path

from fastapi import APIRouter, HTTPException

from api.schemas.research_gap import (
    ResearchGapConfig,
    RESEARCH_DIMENSIONS,
)


router = APIRouter()

# backend/research_gap_config.json
CONFIG_FILE = (
    Path(__file__).resolve().parents[2]
    / "research_gap_config.json"
)


DEFAULT_CONFIG = {
    "gap_discovery": {
        "enabled": True,
        "dimensions": list(RESEARCH_DIMENSIONS.keys()),
        "selection_mode": "all",
    },
    "multi_dimensional_investigation": {
        "enabled": True,
        "strategy": "automatic",
        "combinations": [],
    },
    "minimum_gap_target": 4,
}


# --------------------------------------------------
# GET CURRENT CONFIGURATION
# --------------------------------------------------

@router.get("/config")
def get_research_gap_config():

    try:
        if not CONFIG_FILE.exists():
            return DEFAULT_CONFIG

        with open(CONFIG_FILE, "r", encoding="utf-8") as file:
            config = json.load(file)

        validated = ResearchGapConfig(**config)

        return validated.model_dump()

    except (OSError, json.JSONDecodeError, ValueError) as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not load research gap configuration: {error}",
        )


# --------------------------------------------------
# UPDATE CONFIGURATION
# --------------------------------------------------

@router.put("/config")
def update_research_gap_config(config: ResearchGapConfig):

    try:
        # Convert validated Pydantic model into dictionary.
        config_data = config.model_dump()

        # Ensure the directory exists.
        CONFIG_FILE.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        # Atomic file write.
        temporary_file = CONFIG_FILE.with_suffix(".json.tmp")

        with open(temporary_file, "w", encoding="utf-8") as file:
            json.dump(
                config_data,
                file,
                indent=4,
                ensure_ascii=False,
            )

        temporary_file.replace(CONFIG_FILE)

        return {
            "success": True,
            "message": "Research gap configuration updated successfully.",
            "config": config_data,
        }

    except OSError as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not save configuration: {error}",
        )


# --------------------------------------------------
# GET AVAILABLE RESEARCH DIMENSIONS
# --------------------------------------------------

@router.get("/dimensions")
def get_research_dimensions():

    return {
        "total": len(RESEARCH_DIMENSIONS),
        "dimensions": [
            {
                "key": key,
                "label": value,
            }
            for key, value in RESEARCH_DIMENSIONS.items()
        ],
    }