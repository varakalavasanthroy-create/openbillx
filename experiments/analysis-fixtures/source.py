"""Parse two in-memory examples. No repository or personal files are traversed."""

import json
from importlib.metadata import version

import tree_sitter_python
from tree_sitter import Language, Parser

parser = Parser(Language(tree_sitter_python.language()))
sample = b"# def decoy(): ...\ndef total(amount):\n    return amount\n"
root = parser.parse(sample).root_node
assert not root.has_error
names = [
    node.child_by_field_name("name").text.decode()
    for node in root.named_children
    if node.type == "function_definition"
]
assert names == ["total"]
malformed = parser.parse(b"def total(:").root_node
assert malformed.has_error
print(
    json.dumps(
        {
            "parser": version("tree-sitter"),
            "grammar": version("tree-sitter-python"),
            "functions": names,
            "parse_error_on_malformed_control": malformed.has_error,
        },
        indent=2,
    )
)
