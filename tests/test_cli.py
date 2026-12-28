from portfolio_pipeline.cli import build_parser


def test_sync_parser_accepts_fail_fast() -> None:
    args = build_parser().parse_args(["sync", "--fail-fast"])
    assert args.fail_fast is True


def test_medium_date_import_accepts_an_optional_export_path() -> None:
    args = build_parser().parse_args(
        ["import-medium-dates", "--file", "data/private/medium-export.xml"]
    )
    assert args.file.as_posix() == "data/private/medium-export.xml"
