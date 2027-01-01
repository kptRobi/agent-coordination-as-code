# 00_SYSTEM_INDEX

Procedures, read on demand. 00_START_HERE takes precedence over all of them.

{% for d in documents if d.folder == "System" and d.id != "system-index" -%}
- {{ d.name }}
{% endfor %}
