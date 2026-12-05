import pytest

import click
from click.testing import CliRunner


@pytest.fixture
def runner():
    return CliRunner()


def test_public_constraint_api():
    from click.constraints import ExactlyOneOf
    from click.constraints import MutuallyExclusive
    from click.constraints import RequiredTogether

    assert click.MutuallyExclusive is MutuallyExclusive
    assert click.ExactlyOneOf is ExactlyOneOf
    assert click.RequiredTogether is RequiredTogether
    assert MutuallyExclusive("first", "second").param_names == (
        "first",
        "second",
    )


@pytest.mark.parametrize(
    "constraint_name",
    ["MutuallyExclusive", "ExactlyOneOf", "RequiredTogether"],
)
def test_constraint_constructor_validation(constraint_name):
    constraint = getattr(click, constraint_name)
    with pytest.raises(ValueError, match="at least two"):
        constraint("only")

    with pytest.raises(TypeError, match="must be strings"):
        constraint("first", 2)

    with pytest.raises(ValueError, match="must not be empty"):
        constraint("first", "")

    with pytest.raises(ValueError, match="must be unique"):
        constraint("first", "first")


def test_unknown_parameter_name_fails_during_construction():
    with pytest.raises(ValueError, match="Unknown parameter name 'missing'"):
        click.Command(
            "cli",
            params=[click.Option(["--known"])],
            constraints=[click.MutuallyExclusive("known", "missing")],
        )


def test_duplicate_parameter_name_fails_during_construction():
    with pytest.raises(ValueError, match="is not unique"):
        click.Command(
            "cli",
            params=[click.Option(["--value"]), click.Option(["--value"])],
            constraints=[click.MutuallyExclusive("value", "other")],
        )


def test_mutually_exclusive_rejects_two_supplied_parameters(runner):
    called = []

    @click.command(constraints=[click.MutuallyExclusive("json", "yaml")])
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    def cli(json, yaml):
        called.append(True)

    result = runner.invoke(cli, ["--json", "--yaml"])

    assert result.exit_code == 2
    assert "parameters are mutually exclusive: '--json', '--yaml'" in result.output
    assert called == []


def test_mutually_exclusive_allows_zero_or_one(runner):
    @click.command(constraints=[click.MutuallyExclusive("json", "yaml")])
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    def cli(json, yaml):
        click.echo(f"{json},{yaml}")

    assert runner.invoke(cli).exit_code == 0
    assert runner.invoke(cli, ["--json"]).output == "True,False\n"
    assert runner.invoke(cli, ["--yaml"]).output == "False,True\n"


def test_mutually_exclusive_counts_explicit_false_flag(runner):
    @click.command(constraints=[click.MutuallyExclusive("json", "yaml")])
    @click.option("--json/--no-json", default=False)
    @click.option("--yaml", is_flag=True)
    def cli(json, yaml):
        click.echo("called")

    result = runner.invoke(cli, ["--no-json", "--yaml"])

    assert result.exit_code == 2
    assert "parameters are mutually exclusive" in result.output


def test_exactly_one_of_requires_one_supplied_parameter(runner):
    @click.command(constraints=[click.ExactlyOneOf("json", "yaml")])
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    def cli(json, yaml):
        click.echo("called")

    none = runner.invoke(cli)
    both = runner.invoke(cli, ["--json", "--yaml"])
    one = runner.invoke(cli, ["--json"])

    assert none.exit_code == 2
    assert "exactly one of '--json', '--yaml' is required" in none.output
    assert both.exit_code == 2
    assert one.output == "called\n"


def test_required_together_requires_all_supplied_parameters(runner):
    @click.command(constraints=[click.RequiredTogether("input", "output")])
    @click.option("--input")
    @click.option("--output")
    def cli(input, output):
        click.echo(f"{input},{output}")

    none = runner.invoke(cli)
    partial = runner.invoke(cli, ["--input", "in.txt"])
    all_values = runner.invoke(cli, ["--input", "in.txt", "--output", "out.txt"])

    assert none.exit_code == 0
    assert partial.exit_code == 2
    assert "parameters must be provided together: '--input', '--output'" in partial.output
    assert all_values.output == "in.txt,out.txt\n"


def test_source_precedence_and_presence_semantics(runner, monkeypatch):
    @click.command(constraints=[click.ExactlyOneOf("value", "other")])
    @click.option("--value", envvar="VALUE", prompt=True)
    @click.option("--other", default=None)
    @click.pass_context
    def cli(ctx, value, other):
        click.echo(ctx.get_parameter_source("value").name)

    monkeypatch.setenv("VALUE", "environment")
    environment = runner.invoke(cli)
    commandline = runner.invoke(cli, ["--value", "commandline"])
    prompt = runner.invoke(cli, [], input="prompt\n", env={"VALUE": None})

    @click.command(constraints=[click.ExactlyOneOf("value", "other")])
    @click.option("--value", envvar="VALUE")
    @click.option("--other", default=None)
    @click.pass_context
    def default_cli(ctx, value, other):
        click.echo(ctx.get_parameter_source("value").name)

    default_map = runner.invoke(
        default_cli, [], default_map={"value": "mapped"}, env={"VALUE": None}
    )

    assert environment.output == "ENVIRONMENT\n"
    assert commandline.output == "COMMANDLINE\n"
    assert prompt.output.endswith("PROMPT\n")
    assert default_map.output == "DEFAULT_MAP\n"


def test_parameter_default_does_not_count_as_supplied(runner):
    @click.command(constraints=[click.ExactlyOneOf("value", "other")])
    @click.option("--value", default="default")
    @click.option("--other")
    def cli(value, other):
        click.echo("called")

    result = runner.invoke(cli)

    assert result.exit_code == 2
    assert "exactly one of" in result.output


def test_default_map_falsy_and_none_count_as_supplied(runner):
    @click.command(constraints=[click.ExactlyOneOf("value", "other")])
    @click.option("--value", is_flag=True)
    @click.option("--other", is_flag=True)
    def cli(value, other):
        click.echo("called")

    falsy = runner.invoke(cli, default_map={"value": False})
    explicit_none = runner.invoke(cli, default_map={"value": None})

    assert falsy.exit_code == 0
    assert explicit_none.exit_code == 0


def test_empty_multiple_value_is_missing(runner):
    @click.command(constraints=[click.ExactlyOneOf("many", "other")])
    @click.option("--many", multiple=True)
    @click.option("--other", is_flag=True)
    def cli(many, other):
        click.echo("called")

    result = runner.invoke(cli, default_map={"many": ()})

    assert result.exit_code == 2
    assert "exactly one of" in result.output


def test_empty_nargs_value_is_missing(runner):
    @click.command(constraints=[click.ExactlyOneOf("items", "other")])
    @click.argument("items", nargs=-1)
    @click.option("--other", is_flag=True)
    def cli(items, other):
        click.echo("called")

    empty_result = runner.invoke(cli, default_map={"items": ()})
    supplied_result = runner.invoke(cli, ["a", "b"])

    assert empty_result.exit_code == 2
    assert "exactly one of" in empty_result.output
    assert supplied_result.exit_code == 0
    assert supplied_result.output == "called\n"


def test_constraints_validate_in_declaration_order(runner):
    @click.command(
        constraints=[
            click.ExactlyOneOf("first", "second"),
            click.RequiredTogether("input", "output"),
        ]
    )
    @click.option("--first", is_flag=True)
    @click.option("--second", is_flag=True)
    @click.option("--input")
    @click.option("--output")
    def cli(first, second, input, output):
        pass

    result = runner.invoke(cli)

    assert result.exit_code == 2
    assert "exactly one of '--first', '--second' is required" in result.output


def test_resilient_parsing_skips_constraint_validation():
    cli = click.Command(
        "cli",
        params=[click.Option(["--first"], is_flag=True), click.Option(["--second"], is_flag=True)],
        constraints=[click.ExactlyOneOf("first", "second")],
    )

    ctx = cli.make_context("cli", [], resilient_parsing=True)

    assert ctx.params["first"] is False
    assert ctx.params["second"] is False


def test_mutation_of_constrained_parameter_fails_loudly(runner):
    first = click.Option(["--first"], is_flag=True)
    second = click.Option(["--second"], is_flag=True)
    cli = click.Command(
        "cli",
        params=[first, second],
        constraints=[click.ExactlyOneOf("first", "second")],
    )
    cli.params[0] = click.Option(["--first"], is_flag=True)

    result = runner.invoke(cli, ["--first"])

    assert isinstance(result.exception, RuntimeError)
    assert str(result.exception) == "Command parameters changed after constraints were resolved"


def test_renaming_or_duplicating_constrained_parameter_fails_loudly(runner):
    first = click.Option(["--first"], is_flag=True)
    second = click.Option(["--second"], is_flag=True)
    cli = click.Command(
        "cli",
        params=[first, second],
        constraints=[click.ExactlyOneOf("first", "second")],
    )
    first.name = "renamed"
    duplicate = click.Option(["--third"], is_flag=True)
    duplicate.name = "second"
    cli.params.append(duplicate)

    result = runner.invoke(cli)

    assert isinstance(result.exception, RuntimeError)


def test_removal_of_constrained_parameter_fails_loudly(runner):
    first = click.Option(["--first"], is_flag=True)
    second = click.Option(["--second"], is_flag=True)
    cli = click.Command(
        "cli",
        params=[first, second],
        constraints=[click.ExactlyOneOf("first", "second")],
    )
    cli.params.remove(first)

    result = runner.invoke(cli, ["--second"])

    assert isinstance(result.exception, RuntimeError)
    assert (
        str(result.exception)
        == "Command parameters changed after constraints were resolved"
    )


def test_unrelated_parameter_append_is_allowed(runner):
    first = click.Option(["--first"], is_flag=True)
    second = click.Option(["--second"], is_flag=True)
    cli = click.Command(
        "cli",
        params=[first, second],
        constraints=[click.ExactlyOneOf("first", "second")],
    )
    cli.params.append(click.Option(["--other"], is_flag=True))

    result = runner.invoke(cli, ["--first"])

    assert result.exit_code == 0


def test_group_and_group_command_decorators_accept_constraints(runner):
    @click.group()
    def cli():
        pass

    @cli.command(constraints=[click.RequiredTogether("input", "output")])
    @click.option("--input")
    @click.option("--output")
    def process(input, output):
        click.echo("ok")

    result = runner.invoke(cli, ["process", "--input", "in"])

    assert result.exit_code == 2
    assert "parameters must be provided together" in result.output


def test_group_decorator_enforces_constraints_when_group_executes(runner):
    @click.group(constraints=[click.ExactlyOneOf("first", "second")])
    @click.option("--first", is_flag=True)
    @click.option("--second", is_flag=True)
    def cli(first, second):
        pass

    @cli.command()
    def process():
        click.echo("processed")

    result = runner.invoke(cli, ["process"])

    assert result.exit_code == 2
    assert "exactly one of '--first', '--second' is required" in result.output


def test_nested_group_group_decorator_enforces_constraints(runner):
    @click.group()
    def cli():
        pass

    @cli.group(constraints=[click.MutuallyExclusive("json", "yaml")])
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    def config(json, yaml):
        pass

    @config.command()
    def show():
        click.echo("shown")

    conflict = runner.invoke(cli, ["config", "--json", "--yaml", "show"])
    valid = runner.invoke(cli, ["config", "--json", "show"])

    assert conflict.exit_code == 2
    assert "parameters are mutually exclusive: '--json', '--yaml'" in conflict.output
    assert valid.exit_code == 0
    assert valid.output == "shown\n"


def test_deprecated_positional_argument_remains_compatible():
    first = click.Option(["--first"], is_flag=True)
    second = click.Option(["--second"], is_flag=True)

    command = click.Command(
        "cli",
        None,
        None,
        [first, second],
        None,
        None,
        None,
        "[OPTIONS]",
        True,
        False,
        False,
        True,
        constraints=[click.ExactlyOneOf("first", "second")],
    )

    assert command.deprecated is True
    assert command.constraints[0].param_names == ("first", "second")


def test_custom_invoke_that_calls_super_retains_validation(runner):
    class CustomCommand(click.Command):
        def invoke(self, ctx):
            return super().invoke(ctx)

    @click.command(
        cls=CustomCommand,
        constraints=[click.ExactlyOneOf("first", "second")],
    )
    @click.option("--first", is_flag=True)
    @click.option("--second", is_flag=True)
    def cli(first, second):
        pass

    result = runner.invoke(cli)

    assert result.exit_code == 2
    assert "exactly one of" in result.output
