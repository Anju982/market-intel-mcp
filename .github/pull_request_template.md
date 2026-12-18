## What this changes

<!-- The reasoning, not a restatement of the diff. -->

## Why

<!-- The problem being solved. Link the issue if one exists. -->

## How it was verified

<!-- Commands run, cases checked. "make test passes" alone is rarely enough
     for behaviour changes. -->

## Checklist

- [ ] `make lint` passes
- [ ] `make test` passes
- [ ] New behaviour is covered by a test, or is explained below as untestable
- [ ] Tests needing live credentials are marked `@pytest.mark.integration`
- [ ] `.env.example` updated if a new variable was introduced
- [ ] Docs updated if behaviour or setup changed
- [ ] No credentials, tokens or real chat IDs in the diff

## Notes for the reviewer

<!-- Anything surprising: a deliberate behaviour change, a tradeoff, a
     follow-up you chose not to do here. -->
