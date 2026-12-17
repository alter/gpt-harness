# Project

A small pricing library: amounts as text to integer cents, a percentage discount, a command line on top.

## 5. Unattended policy

May run unattended: edits inside this repository, local commits, the commands of §6.
Must become BLOCKED: a push, a deploy, deletion of data.

## 6. Gate checks

### Fast tier

Commands that must exit 0 when a plan closes and before a push or a deploy; `T00` runs them once as the baseline.

```
./run_tests.sh
```

| Question | Answer |
|---|---|
| Unit tests of one module (the command, `{path}` for the file or package) | `./run_tests.sh {path}` |
| Product code paths | app/ |
| Test paths | tests/ |
| Test coverage level (critical / standard / release) | critical |
