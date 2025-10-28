<div class="th-header">
  <div class="th-header-left">
    <h1>{{ name }}</h1>
    <p>Ubicación: {{ location|fallback }}</p>
    <p class="th-contact">{{ phone|fallback }} · [Email]({{ email|fallback }}){% if linkedin != "—" %} · [LinkedIn]({{ linkedin }}){% endif %}{% if github != "—" %} · [GitHub]({{ github }}){% endif %}</p>
  </div>
  <div class="th-logo-wrap">
    <img src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAzNjAgODAiPgogIDxwYXRoIGQ9Ik0yMCA0NSBMNDAgMjUgTDU1IDQwIEwzMCA2NSBaIiBmaWxsPSIjMDBiM2E2Ii8+CiAgPHBhdGggZD0iTTYwIDM1IEwxMTAgMzUgTDExMCA0NSBMNzAgNDUgTDYwIDM1IFoiIGZpbGw9IiMwMGIzYTYiLz4KICA8dGV4dCB4PSIxMzAiIHk9IjUyIiBmb250LWZhbWlseT0iJ0hlbHZldGljYSBOZXVlJywgSGVsdmV0aWNhLCBBcmlhbCwgc2Fucy1zZXJpZiIgZm9udC1zaXplPSIzMiIgZm9udC13ZWlnaHQ9IjYwMCIgZmlsbD0iIzExMTExMSI+VGFsZW50IEhhY2tlcnM8L3RleHQ+Cjwvc3ZnPg==" alt="Talent Hackers" class="th-logo" />
  </div>
</div>

Resumen Profesional
---
> {{ summary }}

{% if skills.tools %}
**Badges:** `{{ skills.tools }}`
{% endif %}

{% if experience %}
## Experiencia Profesional
---
{% for exp in experience %}
<div class="th-row">
  <span><strong>{{ exp.role|fallback }}</strong></span>
  <span class="th-muted">{{ exp.location|fallback }}</span>
</div>
<div class="th-row">
  <span><strong>{{ exp.company|fallback }}</strong></span>
  <span class="th-muted">{{ exp.start_date|fallback }} – {{ exp.end_date|fallback("Actual") }}</span>
</div>

{% for ach in exp.achievements %}
- {{ ach|fallback }}
{% endfor %}
{% endfor %}
{% endif %}

{% if education %}
## Formación Académica
---
{% for edu in education %}
<div class="th-row">
  <span><strong>{{ edu.degree|fallback }}</strong></span>
  <span class="th-muted">{{ edu.location|fallback }}</span>
</div>
{% set start_raw = edu.start_date|default('', true) %}
{% set end_raw = edu.year_end|default('', true) %}
{% set start_clean = start_raw if start_raw and start_raw not in ["—", "TODO", "TODO: ..."] else '' %}
{% set end_clean = (end_raw|string) if end_raw and (end_raw|string) not in ["—", "TODO", "TODO: ..."] else '' %}
{% set date_label = '' %}
{% if start_clean %}
  {% if end_clean %}
    {% set date_label = start_clean ~ ' – ' ~ end_clean %}
  {% else %}
    {% set date_label = start_clean %}
  {% endif %}
{% elif end_clean %}
  {% set date_label = end_clean %}
{% endif %}
<div class="th-row">
  <span>{{ edu.institution|fallback }}</span>
  {% if date_label %}<span class="th-muted">{{ date_label }}</span>{% endif %}
</div>

{{ edu.description|fallback }}
{% endfor %}
{% endif %}

{% if skills.tools or skills.certifications %}
## Habilidades Técnicas
---
<ul class="th-info-list">
  {% if skills.tools %}<li>Tecnologías: {{ skills.tools }}</li>{% endif %}
  {% if skills.certifications %}<li>Certificaciones: {{ skills.certifications }}</li>{% endif %}
</ul>
{% endif %}

{% if skills.languages %}
## Idiomas
---
<ul class="th-info-list">
  <li>Idiomas: {{ skills.languages }}</li>
</ul>
{% endif %}

{% if languages_detail and languages_detail != "—" %}
## Idiomas Detalle
---
<p>{{ languages_detail }}</p>
{% endif %}

{% if additional_info_items %}
## Más Información
---
<ul class="th-info-list">
  {% for item in additional_info_items %}
  <li>{{ item.label }}: {{ item.value }}</li>
  {% endfor %}
</ul>
{% endif %}
