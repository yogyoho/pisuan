from pisuan.agents.toolkits.registry import get_all_tool_instances


def test_builtin_tool_arg_schemas_generate_json_schema():
    failures = []
    for tool_obj in get_all_tool_instances():
        schema = getattr(tool_obj, "args_schema", None)
        if not schema:
            continue
        try:
            schema.model_json_schema()
        except Exception as exc:
            failures.append(f"{tool_obj.name}: {exc}")
    assert failures == []
