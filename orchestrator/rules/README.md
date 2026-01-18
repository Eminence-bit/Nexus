# Command Rules

This directory contains rule definitions for command routing.

Rules allow fast, deterministic command matching without LLM calls.

## Rule Format

Rules are defined in TOML files:

```toml
[[rule]]
pattern = "open (.*)"
action = "launch_application"
priority = 10

[[rule]]
pattern = "email (.*)"
action = "send_email"
priority = 5
```

## Priority

Higher priority rules are matched first. Use priority to handle overlapping patterns.

## Actions

Actions correspond to workflow names or plugin methods.
