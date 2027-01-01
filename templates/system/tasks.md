# TASKS: the board "{{ board.name }}"

| List | Purpose |
| --- | --- |
{% for l in board.lists -%}
| {{ l.name }} | {{ l.purpose }} |
{% endfor %}
## Cards

1. Look for an existing card first, including finished ones.
2. Give a card a concrete title, a short description, a checklist if needed and a link to its document.
3. Set deadlines and owners only when a person agreed to them.
4. After an error, check the state before you retry.
5. Move a card to Done only when the work is confirmed. One ticked item does not finish a task.

Before you add a link, check who can see the card. Do not widen access to a document.
