import ssl
from pathlib import Path

# Codex's Windows Python reads this file beside ssl.py whenever it creates an SSL context.
rejected_cas = Path(ssl.__file__).with_name("codex-rejected-cas.pem")
datas = [(str(rejected_cas), ".")] if rejected_cas.is_file() else []
