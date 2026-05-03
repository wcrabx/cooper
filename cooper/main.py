import typer

from cooper.commands import (
    activate,
    config,
    diff,
    doctor,
    explain,
    log,
    onboard,
    purge,
    rollback,
    rollup,
    run,
    ship,
)

app = typer.Typer(
    name="cooper",
    help="Cooper — Python application lifecycle manager",
    no_args_is_help=True,
)

app.command("ship")(ship.ship)
app.command("onboard")(onboard.onboard)
app.command("activate")(activate.activate)
app.command(
    "run",
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)(run.run)
app.command("rollback")(rollback.rollback)
app.command("explain")(explain.explain)
app.command("diff")(diff.diff)
app.command("log")(log.log)
app.command("doctor")(doctor.doctor)
app.command("purge")(purge.purge)
app.command("rollup")(rollup.rollup)
app.add_typer(config.app, name="config")


def main() -> None:
    app()


if __name__ == "__main__":  # pragma: no cover
    main()
