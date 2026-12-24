# 2. Write theories in a small language, not Python

**Decision.** Theories are expressions checked against an allow-list and evaluated by walking
the syntax tree.

**Why.** Some theories are written by a language model. Running its Python would need a
sandbox, and look-ahead bugs could hide anywhere. In a small language both problems are solved
in one place, and people can read a theory at a glance.

**Cost.** A writer cannot invent a new kind of model, only new terms. If that proves to be the
limit, revisit this with a real sandbox.
