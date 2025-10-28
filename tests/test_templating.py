from core import schema, templating


def test_render_markdown_produces_content():
    profile = schema.CandidateProfile(
        name="Jane Doe",
        location="Madrid",
        phone="+34 600 111 222",
        email="jane@example.com",
        linkedin="https://linkedin.com/in/jane",
        experience=[
            schema.ExperienceEntry(
                role="Product Manager",
                company="Acme",
                start_date="2021-01",
                end_date="Present",
                achievements=["Mejoró NPS en 10 puntos."],
            )
        ],
        education=[
            schema.EducationEntry(
                degree="MBA",
                institution="IE",
                year_end=2018,
                description="Programa ejecutivo.",
            )
        ],
        skills=schema.Skills(
            languages="Español (Nativo)",
            tools="SQL, Figma",
            certifications="Scrum Master",
        ),
        languages_detail="Español nativo; Inglés C1",
        additional_info="Disponible para viajes.",
    )

    markdown = templating.render_markdown(profile, "classic")
    assert "Jane Doe" in markdown
    assert "Product Manager" in markdown
    assert "Español nativo" in markdown
