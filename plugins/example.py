"""Local example plugin, executed only when configured on PC."""
def run(args):
    if not isinstance(args, dict): raise ValueError("Expected object")
    return {"ok": True}
