People and agents share this board.

{% for l in board.lists -%}
- **{{ l.name }}**: {{ l.purpose }}
{% endfor %}
Agents follow the TASKS procedure in shared memory. Changes people make by hand take precedence.
