"""Curated legal references linked to rule IDs.

References are looked up deterministically by rule ID and shown to the user next to a flag. They are never
added to the language model prompt, so the model cannot misquote or extend them.
"""

from functools import lru_cache
from pathlib import Path
import yaml

FIELDS = ("source", "provision", "summary", "summary_hi", "applies", "applies_hi", "url")


@lru_cache(maxsize=1)
def catalog() -> dict:
    data = yaml.safe_load((Path(__file__).parent / "references.yaml").read_text(encoding="utf-8"))
    sources, links = data["sources"], data["links"]
    for sid, entry in sources.items():
        missing = [field for field in FIELDS if field not in entry]
        if missing:
            raise ValueError(f"Reference {sid} is missing {missing}")
        if not str(entry["url"]).startswith("https://"):
            raise ValueError(f"Reference {sid} must use an https URL")
    for doc_type, mapping in links.items():
        for rule_id, ids in mapping.items():
            unknown = [sid for sid in ids if sid not in sources]
            if unknown:
                raise ValueError(f"{doc_type}.{rule_id} links to unknown references {unknown}")
    return data


def references_for(flag_id: str, doc_type: str, jurisdiction: str = "india") -> list[dict]:
    """Return references for a rule; only the India catalogue exists, so other jurisdictions get none."""
    if jurisdiction != "india":
        return []
    data = catalog()
    return [{"id": sid, **{field: data["sources"][sid][field] for field in FIELDS}}
            for sid in data["links"].get(doc_type, {}).get(flag_id, [])]
