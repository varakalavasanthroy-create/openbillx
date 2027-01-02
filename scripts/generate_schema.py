import json
from pathlib import Path

from grove.main import app

Path("packages/api-client/openapi.json").write_text(json.dumps(app.openapi(), indent=2) + "\n")
event = app.openapi()["components"]["schemas"]["Change"]
Path("integrations/lifecycle-event.schema.json").write_text(
    json.dumps({"$schema": "https://json-schema.org/draft/2020-12/schema", **event}, indent=2) + "\n"
)
