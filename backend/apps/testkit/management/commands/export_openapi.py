"""Export or verify the committed OpenAPI schema (docs/openapi.json)."""

import json
from argparse import ArgumentParser
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from config.api import api


class Command(BaseCommand):
    help = "Export OpenAPI schema to docs/openapi.json or check for drift (--check)."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument(
            "--output",
            default=str(settings.REPO_ROOT / "docs" / "openapi.json"),
            help="Target path for openapi.json",
        )
        parser.add_argument(
            "--check",
            action="store_true",
            help="Fail if the committed OpenAPI file differs from the live schema.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        output_path = Path(options["output"])
        schema = api.get_openapi_schema()
        rendered = json.dumps(schema, indent=2, sort_keys=True) + "\n"

        if options["check"]:
            if not output_path.is_file():
                raise CommandError(f"OpenAPI schema file missing: {output_path}")
            existing = output_path.read_text(encoding="utf-8")
            if existing != rendered:
                raise CommandError(
                    f"OpenAPI schema drift detected in {output_path}. "
                    "Run `just openapi-export` and commit the updated file."
                )
            self.stdout.write(self.style.SUCCESS("OpenAPI schema is up to date."))
            return

        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered, encoding="utf-8", newline="\n")
        self.stdout.write(self.style.SUCCESS(f"Wrote OpenAPI schema to {output_path}"))
