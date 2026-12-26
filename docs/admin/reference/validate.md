---
title: Checking a Course
parent: Reference
nav_order: 3
has_children: false
---

# Checking a Course with `llmgrader_validate`

```
llmgrader_validate units/unit02_fsm/prob/fsm.xml   # one unit
llmgrader_validate                                  # ./llmgrader_config.xml and every unit it lists
```

It runs the same schema and rubric checks the portal and `create_soln_pkg`
run, and reports each problem with its file and line. On top of those it
checks that:

- every `<img>` resolves to a file. A `/pkg_assets/...` path resolves
  through the config's `<assets>`;
- no image carries a `/c/<course>/` prefix, which the portal adds itself;
- the unit is listed in the config. A unit that isn't is left out of the
  package, which gets a warning.

It calls no model and writes nothing, so it's free to run after every edit.
The exit code is 0 when there are no errors, and 1 otherwise. With
`--strict`, warnings count as errors too.
