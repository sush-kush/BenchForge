Implement declarative cross-parameter constraints in the Click 8.5.1 source
tree in the current working directory.

Add the public classes `MutuallyExclusive`, `ExactlyOneOf`, and
`RequiredTogether`, available from both `click` and `click.constraints`.
Each constructor accepts two or more unique, non-empty parameter names.
Resolve names against `Parameter.name` during command construction and raise
`ValueError` for unknown or non-unique command parameter names.

Add an optional `constraints` argument to `Command` and preserve the existing
positional constructor arguments. It must work through `click.command`,
`click.group`, `Group.command`, and `Group.group` construction paths.

The constraints have these semantics:

- `MutuallyExclusive`: at most one named parameter is supplied.
- `ExactlyOneOf`: exactly one named parameter is supplied.
- `RequiredTogether`: either none or all named parameters are supplied.
- Values from command line, environment variables, prompts, and
  `Context.default_map` count as supplied, including falsy and explicit
  `None` values from `default_map`.
- Ordinary parameter defaults do not count as supplied.
- Explicitly provided false flags count as supplied.
- Empty `multiple` or empty `nargs` values count as missing.
- Validate after parameter processing and before the callback. Skip validation
  during resilient parsing.

Use the existing `UsageError` mechanism and these exact messages, preserving
the parameter display order:

- `parameters are mutually exclusive: '--json', '--yaml'`
- `exactly one of '--json', '--yaml' is required`
- `parameters must be provided together: '--input', '--output'`

Bind constraints to the original parameter objects. Before validation, detect
removal, replacement, renaming, or duplicate names in the public `params`
list and raise:
`Command parameters changed after constraints were resolved`.
Appending unrelated parameters is allowed. Custom command lifecycles that
bypass the base parsing or invocation hooks are outside the supported scope.

Do not change unrelated Click behavior. Run the focused acceptance tests and
the existing regression suite before finishing.
