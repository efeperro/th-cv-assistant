from core import schema


def test_candidate_profile_model_normalizes_fields():
    data = {
        "name": " Jane Doe ",
        "email": "jane@example.com",
        "experience": [
            {
                "role": "PM",
                "company": "Acme",
                "start_date": "2021",
                "end_date": "Present",
                "achievements": [" Lideró equipo "],
            }
        ],
        "education": [
            {
                "degree": "MBA",
                "institution": "IE",
                "year_end": "2016",
                "description": " Programa ejecutivo ",
            }
        ],
        "skills": {"tools": "SQL"},
        "provenance": {
            "name": [
                {
                    "source": "legacy_cv",
                    "start_char": 0,
                    "end_char": 8,
                    "confidence": 0.8,
                }
            ]
        },
        "confidence": {"name": 0.8},
    }
    profile = schema.CandidateProfile.model_validate(data)
    assert profile.name == "Jane Doe"
    assert profile.experience[0].start_date == "2021-01"
    assert profile.education[0].year_end == 2016
    assert profile.skills.tools == "SQL"
    assert profile.provenance["name"][0].source == "legacy_cv"


def test_empty_profile_contains_uncertainty():
    profile = schema.empty_profile()
    assert "name" in profile.uncertainties
